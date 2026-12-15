# In-AOS SysTest runner (dev only)

A JSON custom service that runs named SysTest classes **inside the AOS** with `SysTestRunner` and returns one row per test method. It is how `xpp-run-tests` runs tests where `SysTestConsole.17.0.exe` can't (the 10.0.46 dev VM). Verified there on 2026-12-10: 3–4 s for 8 tests, and it went red with the real message when a test broke.

**Never ship it.** It runs arbitrary test code on request. Keep it, with the tests, in a test-only module that no deployable package includes. Only system administrators may call it, and only for classes that carry your prefix, end in `Test` and extend `SysTestCase`. The verified run had it in the dev VM's main module; the test-only module is the rule, not yet built and run.

It was verified in a module whose `Descriptor` `ModuleReferences` were `ApplicationFoundation`, `ApplicationPlatform`, `ApplicationSuite`, `Ledger` and `TestEssentials` (SysTest). Start from that set; a smaller one wasn't tried. Replace `TAG` with your prefix.

## Service class

```xpp
/// <summary>
/// Dev-only: runs TAG SysTest classes inside the AOS and returns the results as JSON.
/// POST /api/services/TAGDevServices/TestRunner/RunTests  {"testClasses": "TAGWidgetTest,TAGOtherTest"}
/// </summary>
public final class TAGDevTestService
{
    /// <summary>Runs the given test classes.</summary>
    /// <param name = "testClasses">Comma-separated class names, each TAG*Test, or Class.method for one method.</param>
    /// <returns>JSON per class: {"<class>": {"passed", "failed", "tests": [{"test", "outcome", "ms", "message"}]}}.</returns>
    public str RunTests(str testClasses)
    {
        Newtonsoft.Json.Linq.JObject json = new Newtonsoft.Json.Linq.JObject();
        List names = strSplit(testClasses, ',');
        ListEnumerator enumerator = names.getEnumerator();

        if (!isSystemAdministrator())
        {
            throw error('Only system administrators can run tests.');
        }

        while (enumerator.moveNext())
        {
            str entry = strLRTrim(enumerator.current());        // a class, or Class.method
            int dot = strScan(entry, '.', 1, strLen(entry));
            ClassName className = dot ? subStr(entry, 1, dot - 1) : entry;
            MethodName methodName = dot ? subStr(entry, dot + 1, strLen(entry)) : '';
            ClassId classId = className2Id(className);

            if (!(strStartsWith(className, 'TAG') && strEndsWith(className, 'Test'))
                || !classId
                || !SysDictClass::isSuperclass(classId, classNum(SysTestCase)))
            {
                throw error(strFmt('%1 is not a TAG SysTest class.', className));
            }

            TAGTestResultListener listener = new TAGTestResultListener();
            SysTestRunner runner;
            if (methodName)
            {
                SysTestCase testCase = new SysDictClass(classId).makeObject();
                SysTestSuite suite = new SysTestSuite(testCase, false);
                suite.addTest(testCase, methodName);
                runner = new SysTestRunner(suite);
            }
            else
            {
                runner = new SysTestRunner(className);
            }
            runner.getResult().addListener(listener);
            runner.run();

            json.Add(entry, Newtonsoft.Json.Linq.JObject::Parse(listener.toJson()));
        }

        return Newtonsoft.Json.JsonConvert::SerializeObject(json);
    }
}
```

## Listener

```xpp
/// <summary>Collects SysTest results per test method as JSON.</summary>
public final class TAGTestResultListener implements SysTestListener
{
    private Newtonsoft.Json.Linq.JArray tests = new Newtonsoft.Json.Linq.JArray();
    private Map failures = new Map(Types::String, Types::String);
    private Set reported = new Set(Types::String);
    private int passed;
    private int failed;

    public void addFailure(SysTestListenerData _data)
    {
        str key = _data.parmTestName();
        str text = failures.exists(key) ? failures.lookup(key) + ' ' : '';
        failures.insert(key, text + _data.parmMessage());
    }

    public void endTest(SysTestListenerData _data)
    {
        str key = _data.parmTestName();
        boolean ok = _data.parmResult() == SysTestStatus::Passed && !failures.exists(key);
        Newtonsoft.Json.Linq.JObject test = new Newtonsoft.Json.Linq.JObject();
        test.Add('test', new Newtonsoft.Json.Linq.JValue(key));
        test.Add('outcome', new Newtonsoft.Json.Linq.JValue(ok ? 'Passed' : enum2Symbol(enumNum(SysTestStatus), _data.parmResult())));
        test.Add('ms', new Newtonsoft.Json.Linq.JValue(System.Convert::ToInt64(_data.parmTime())));
        test.Add('message', new Newtonsoft.Json.Linq.JValue(failures.exists(key) ? failures.lookup(key) : ''));
        tests.Add(test);
        reported.add(key);
        if (ok) { passed++; } else { failed++; }
    }

    public str toJson()
    {
        // A failure that never got an endTest (a setUpTestCase or class-level error, if the
        // runner reports one that way) becomes a failed row instead of vanishing.
        int failedAll = failed;
        MapEnumerator orphans = failures.getEnumerator();
        while (orphans.moveNext())
        {
            str key = orphans.currentKey();
            if (!reported.in(key))
            {
                str message = orphans.currentValue();
                Newtonsoft.Json.Linq.JObject test = new Newtonsoft.Json.Linq.JObject();
                test.Add('test', new Newtonsoft.Json.Linq.JValue(key));
                test.Add('outcome', new Newtonsoft.Json.Linq.JValue('Failed'));
                test.Add('ms', new Newtonsoft.Json.Linq.JValue(System.Convert::ToInt64(0)));
                test.Add('message', new Newtonsoft.Json.Linq.JValue(message));
                tests.Add(test);
                failedAll++;
            }
        }

        Newtonsoft.Json.Linq.JObject json = new Newtonsoft.Json.Linq.JObject();
        json.Add('passed', new Newtonsoft.Json.Linq.JValue(System.Convert::ToInt64(passed)));
        json.Add('failed', new Newtonsoft.Json.Linq.JValue(System.Convert::ToInt64(failedAll)));
        json.Add('tests', tests);
        return Newtonsoft.Json.JsonConvert::SerializeObject(json);
    }

    // The rest of SysTestListener, empty:
    public void addInformation(SysTestListenerData _data) {}
    public void open() {}
    public void close() {}
    public void startSuite(SysTestListenerData _data) {}
    public void endSuite(SysTestListenerData _data) {}
    public void startTest(SysTestListenerData _data) {}
    public void registerStartSuite(SysTestListenerData _data) {}
    public void registerEndSuite(SysTestListenerData _data) {}
    public void registerTest(SysTestListenerData _data) {}
}
```

In the AOT XML each method is its own `<Method>` with a CDATA `<Source>` (`reference/xpp-templates.md`).

**The method form** (`Class.method`, added 2026-12-15) comes from a product's copy of this runner, where it was added at the close of its third phase to keep calls under a UDE's gateway limit (`xpp-run-tests`). It isn't compiled in this file's copy. A method name that doesn't exist in the class: what `SysTestSuite` does then wasn't observed, so check that the reply has a row for it.

The `reported` set and the orphan rows in `toJson` were added after the verified run, so they aren't compiled or run yet. Whether `SysTestRunner` ever reports a failure without an `endTest` wasn't observed either way. A class that comes back with no rows at all ran nothing: `xpp-run-tests` reports it as not run, not as passed.

## Service and service group

```xml
<AxService xmlns:i="http://www.w3.org/2001/XMLSchema-instance">
  <Name>TAGDevTestService</Name>
  <Class>TAGDevTestService</Class>
  <ExternalName>TestRunner</ExternalName>
  <ServiceOperations>
    <AxServiceOperation><Name>RunTests</Name><Method>RunTests</Method></AxServiceOperation>
  </ServiceOperations>
</AxService>

<AxServiceGroup xmlns:i="http://www.w3.org/2001/XMLSchema-instance">
  <Name>TAGDevServices</Name>
  <Services>
    <AxServiceGroupService><Name>TestRunner</Name><Service>TAGDevTestService</Service></AxServiceGroupService>
  </Services>
</AxServiceGroup>
```

The URL uses the service's **external name** (`TestRunner`), not the class name.

## Calling it

```sh
# token for the environment (never printed); the caller must be a system administrator in F&O
token="$(az account get-access-token --resource "$FNO_URL" --query accessToken -o tsv)"
printf '{"testClasses":"%s"}' TAGWidgetTest > body.json
curl -sS -X POST "$FNO_URL/api/services/TAGDevServices/TestRunner/RunTests" \
  -H @<(printf 'Authorization: Bearer %s\nContent-Type: application/json\n' "$token") --data @body.json
```

The reply body is a JSON **string** holding the JSON (the operation returns `str`), so parse it twice. A row's `outcome` is `Passed`, or the `SysTestStatus` symbol, with the failure messages in `message`.
