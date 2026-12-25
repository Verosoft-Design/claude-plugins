---
name: xpp-write-test
description: Write an X++ SysTest test class (SysTestCase) for Dynamics 365 Finance and Operations, red first, with test data from the Acceptance Test Library (ATL) for standard tables and plain buffers for your own. Use when asked to write, scaffold or generate X++ tests, to pin a bug with a failing test, or for the red step of TDD.
argument-hint: "[class or table under test] [behaviour]"
---

# Write an X++ test

The rules here are the short form. The MCP holds the long form, taken from the shipped code base (784 test classes, 1,105 ATL data classes, read on a VM on 2026-09-02). Read it before the first test in a session: `get_knowledge` with kind `knowledge` and topics `["unit-testing", "systest-attributes", "test-data-atl"]`.

## Decide first

- **Which framework.** A rule such as validation, a calculation or defaulting gets a SysTestCase unit test. A business process (create an order, post it, check the journal) also uses SysTestCase, with its arrange step from ATL.
- **Where it lives.** In the model under test: TAG's tests go in the TAG model itself (decided 2026-11-02), not in a separate test package. `SysTestCase` needs `TestEssentials` in the model's Descriptor `ModuleReferences`; ATL also needs `ATLApplicationSuite` and `AtlFoundation` (`AtlPersonnel` for HR). Add the missing ones with `d365fo_file` (`objectType="model-descriptor"`, `operation="add-module-reference"`) when the first test needs them, and say so in the PR. Before TAG's first deployable package goes to a sandbox or production, check that it installs with these references; if it doesn't, moving the tests to a test package is the fix.
- **What it pins.** One behaviour per method, named for it: `testDueDateDefaultsFromLeadTime`, not `testInit`.

## Shape (as shipped tests use it)

```xpp
[
SysTestTarget(classStr(TAGWorkOrderDefaults), UtilElementType::Class),
SysTestGranularity(SysTestGranularity::Unit)
]
class TAGWorkOrderDefaultsTest extends SysTestCase
{
    public void setUp()
    {
        super();
        // shared arrange; each test method's writes are rolled back afterwards (AutoRollback, the default)
    }

    [SysTestMethod]
    public void testDueDateDefaultsFromLeadTime()
    {
        // Arrange
        TAGControls controls = TAGControls::find();   // own table: plain buffer + initValue()/insert()
        // Act
        // Assert: a value, a count or a RecId (assertNotNull on a buffer only says a select found a row)
        this.assertEquals(expected, actual, 'due date = today + lead time');
    }
}
```

- The class extends `SysTestCase`, which gives you the asserts: `assertEquals`, `assertNotEqual`, `assertTrue`, `assertFalse`, `assertRealEquals`, `assertUTCDateTimeEquals`, `fail`, …
- Methods are `public void`, carry `[SysTestMethod]` and are named `test…`. Several attributes on one method share **one** bracket: `[SysTestMethod, SysTestCheckInTest]`. Two bracket lines is a parse error.
- **Expected exceptions are declared before the call:** `this.parmExceptionExpected(true, 'message');`. There is no `assertExpectedException`.
- **Isolation:** each method's writes are rolled back. Don't use the obsolete `SysTestSuiteCompanyIsolate*` suites; use `[SysTestCaseDataDependency('usmf')]` or `changecompany` when a company matters. `[SysTestCaseAutomaticNumberSequences]` when the code draws numbers.
- **Test behaviour that depends on transaction level 0 in a `TestTransactionMode::None` class.** That covers a runner's reply codes and its retry, a batch loop that records a failure and continues, and "nothing written" after a refusal: a catch-all sees the error, and `retry` runs, only outside a transaction (`xpp-conventions-classes`, Transactions). Learn describes the modes this way [Learn testing]:
  - `AutoRollback`: "Default. Provides the best isolation. All transactions roll back by using SQL save points, and all database statements route to the main connection, including user connections. No data persists." Learn doesn't say at which `appl.ttsLevel()` the code under test runs, and it isn't measured here (a default test that asserts `appl.ttsLevel()` would settle it), so don't count on level 0 in a default test.
  - `LegacyRollback`: "Wrap each test method in a ttsBegin and ttsAbort", so the code under test runs inside that transaction.
  - `None`: "Only use for debugging. Provides no isolation." Nothing is rolled back.

  Put the level-0 tests in a class with `[SysTestTransaction(TestTransactionMode::None)]`, give them their own test data (codes only the test uses), and delete what they write in `setUp` and `tearDown`. A product model's level-0 tests ran that way on a 10.0.46 dev environment (observed). For "refused with your message" alone, `parmExceptionExpected` works in a default test, but the test method ends at the exception, so "nothing written" can't be asserted after it there.
- **Date the code from the session date, so a test can set it.** A test that needs "today" to be a given day sets it with `systemDateSet(<date>)` in `setUp` and puts it back in `tearDown`. Code under test must read it with `DateTimeUtil::getSystemDate(<zone>)` (or `systemDateGet()`), with the company's zone for a business date (`xpp-conventions-classes`, Dates). `DateTimeUtil::getToday(<zone>)` ignores `systemDateSet` and keeps the real date (observed in a product's tests on a 10.0.46 dev environment), so a test of code that reads it passes or fails with the calendar. Learn: `systemDateGet` returns the session date if one is set, otherwise the system date, which `systemDateSet` changes; it doesn't say which `DateTimeUtil` methods follow it [Learn dates]. Read business dates through one helper, so a test controls them all.
- **A concurrency test waits for the other session, never for a fixed moment.** To test what happens while another session holds a row (an update conflict, a wait, a refusal), start the other session (`runAsync`, in a `TestTransactionMode::None` class, since it needs committed rows), then poll until it holds the row before you act: a read that skips locked rows doesn't find it.

  ```xpp
  /// True once another session has locked the row; false when that didn't happen in time.
  private static boolean isLockedWithin(RefRecId _rowId, int _seconds)
  {
      utcdatetime giveUpAt = DateTimeUtil::addSeconds(DateTimeUtil::utcNow(), _seconds);
      MyTable row;

      row.disableCache(true);                 // a cached answer takes no lock and skips none
      do
      {
          ttsbegin;                           // our own lock ends with this transaction
          row.readPast(true);                 // leave out a row that another process has locked
          select pessimisticLock RecId from row
              where row.RecId == _rowId;
          ttscommit;

          if (!row.RecId)
          {
              return true;
          }
          sleep(100);
      }
      while (DateTimeUtil::utcNow() < giveUpAt);

      return false;
  }
  ```

  The row must exist and be committed, since a missing row reads the same as a locked one. Assert that the method returned true, with a generous limit (120 s). The sample is written from Learn's descriptions of `readPast` [Learn system tables] and `pessimisticLock` [Learn select], and wasn't compiled as it stands. For a lock that isn't on a row (a run lock of your own), poll that instead. A fixed `sleep` before acting passed on a dev VM and failed on a UDE under load: the other session started late, and the test went ahead before it held anything (observed on a 10.0.49 UDE, in three test classes).
- **What a rollback test can't see.** A missing `ttsbegin` or `forupdate` ("Cannot edit a record in …") passes inside the rollback transaction and fails in production (observed on a 10.0.49 UDE, 2026-12-16). Give each write path one `TestTransactionMode::None` test.
- **Don't hold rows past a failure.** In a `None` test, code that fails between `ttsbegin` and `ttscommit` can keep its locks, and the next test hangs on them. Give each class its own codes, so that two classes never share rows, and catch in the test to `ttsabort` before you fail it (the cause was observed on a 10.0.49 UDE, 2026-12-17; this way out is our advice and wasn't run).
- **Numbers don't roll back.** A rolled-back test still uses up numbers from a noncontinuous sequence. Learn says the same of a cancelled transaction. [Learn numbers] Assert the number the code returned, or read the sequence's next one. Never expect "highest + 1".
- **Dates meet calendars and closed periods.** F&O moves a planned order's date off a closed calendar day: a due date 30 days out fell on a Saturday and came back as the Friday before (observed on a 10.0.49 UDE, 2026-12-17). Pick a day that the calendar has open, or assert against the calendar. Pick posting dates in an open fiscal period, read from the ledger and not written in the test.
- **Put parameters back before you delete fixtures**, or a failing delete leaves the company with the test's settings. Do it in `tearDown`, and again in `setUp` from known values, since a run that was cut off never reached `tearDown`.
- **Wait for another process with a limit**: a poll of a few seconds and a deadline for each step, and the process's state in the failure message.
- **Two sessions in one test need a real wait.** Prove that the second one waits (its time) and that it then sees the first one's write; "both finished" also passes when no lock was taken (`xpp-conventions-classes`, lock reads).
- **X++ compares strings without case.** `==` finds "abc" equal to "ABC"; use `strCmp` when the case is what you test. (Observed on a 10.0.46 dev VM: a test of upper-casing passed against code that never upper-cased.)
- **Build the fixture, don't find it.** A demo item, vendor or asset brings its own settings (a depreciating asset posts adjustments of its own), and another environment may not have it.
- **ATL arrange:** `AtlDataRootNode data = AtlDataRootNode::construct();` then `CustTable customer = data.cust().customers().default().record();`. Forgetting `.record()` is a type error. `default()` reuses demo data, `createDefault()` makes a new record, and transactions only have `createDefault()`. ATL doesn't cover your own tables.
- **No mocking framework:** isolate dependencies behind a small class or interface you can swap.

## Red first, then green

1. Scaffold: MCP `generate_object` (mode `pattern`, pattern `systest`, name the target class) emits one method per target method, each ending in `this.fail(...)`. Or write the class by hand from the shape above. Register it in the `.rnrproj`; `d365fo_file` create does it.
2. Write the assertion for the behaviour. Build (`xpp-build`): red must be a **failing assertion**, not a broken file.
3. Run it (`xpp-run-tests`) and see it fail for the right reason. A test that passes on its first run has proven nothing.
4. Implement, build, run again: green. Then run the model's other test classes.

Without a VM run, say so: "test written and lint-clean; not compiled; not run".

Evidence to quote: the class and method names, the red run's failure message, the green run's totals.

## References

- [Learn testing] Testing and validations (test isolation, `TestTransactionMode`; read 2026-12-12): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/perf-test/testing-validation
- [Learn numbers] Number sequences overview (numbers skipped when a transaction is cancelled; read 2026-12-18): https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/organization-administration/number-sequence-overview
- [Learn dates] X++ date runtime functions (`systemDateGet`, `systemDateSet`, `today`; read 2026-12-15): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-date-run-time-functions
- [Learn system tables] System tables, `Common` (`readPast`, `setTmp`, `isTempDb`; read 2026-12-18): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/system-tables
- [Learn select] X++ select statement (`pessimisticLock`; read 2026-12-18): https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/dev-ref/xpp-data/xpp-select-statement

Time bounds and statement counts in tests: `xpp-performance`.
