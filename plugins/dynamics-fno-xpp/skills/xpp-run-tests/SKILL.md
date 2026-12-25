---
name: xpp-run-tests
description: Run X++ SysTest classes inside the Dynamics 365 F&O AOS through a dev-only JSON runner service and report pass/fail per test method (verified on a 10.0.46 dev VM, where SysTestConsole crashes). Use for the red and green steps of TDD, to reproduce a bug with a failing test, and as verification evidence before claiming X++ work is done. Needs a build loaded in the AOS.
argument-hint: "[test class,...]"
---

# Run SysTest classes

**Status: verified on a 10.0.46 dev VM** (platform 7.0.7778.29, 2026-12-10) with the **in-AOS runner**: a dev-only custom service that runs the named classes with `SysTestRunner` inside the AOS. **3–4 s for 8 tests**, and it went red with the real message when a test broke. `SysTestConsole.17.0.exe` does not run on that VM (section 3). **Verified on a 10.0.49 UDE too** (2026-12-11): the same runner, deployed with the test module by `ude-deploy.ps1` (`fno-ude`), ran 14 tests in 69.5 s on the first run after the first deploy, then 18 tests in 23.4 s, 18.3 s and 16.5 s, and in 21 s right after a code-only deploy. The UDE was provisioned without test modules: a test module that uses only the `SysTest*` classes (Application Foundation) needs none.

Never report tests as passing without a run. No environment, a module that can't be built (someone else's uncommitted work), or no SysTest class means the status is "not run".

## 0. Before running

1. **Build, sync if tables changed, and recycle the AOS** (`xpp-build`, `xpp-db-sync`). The runner runs what the AOS has loaded; it answers 12 s after the recycle (it doesn't wait for OData's `$metadata`).
2. **A real test class:** it extends `SysTestCase` (see `xpp-write-test`), carries your prefix and ends in `Test`.
3. **The runner is deployed:** `${CLAUDE_PLUGIN_ROOT}/reference/xpp-systest-runner.md` has the service class, the listener, the service and the service group. It lives in a test-only module with the tests, never in a deployable package. The caller must be a system administrator.

## 1. Run

```sh
token="$(az account get-access-token --resource "$FNO_URL" --query accessToken -o tsv)"   # never print it
printf '{"testClasses":"%s"}' TAGWidgetTest,TAGOtherTest > body.json
curl -sS -X POST "$FNO_URL/api/services/TAGDevServices/TestRunner/RunTests" \
  -H @<(printf 'Authorization: Bearer %s\nContent-Type: application/json\n' "$token") --data @body.json
```

- The az CLI's delegated token for a user who is a system administrator in F&O works; no app registration is needed on a dev environment. (`xpp-custom-services` has the auth for anything else.)
- `testClasses` takes one or more classes, comma-separated. With the runner's method form (`reference/xpp-systest-runner.md`), an entry can also be one method, `MyWidgetTest.testDueDate`; without it, put a method you iterate on in its own small class while you work.
- **On a UDE, keep each call under 16 minutes.** The environment's gateway answers 504 after 960 s while the call goes on running in the AOS (observed on 10.0.49 UDEs, 2026-12-15). Send a long suite as several calls, a few classes each, and a slow class one method at a time. A call your side cut off (a 504, a shell time limit) is still running: wait for it before you run the same classes again as the same user, or the two runs meet in the same rows (observed: a rerun failed that way). **Send one test call at a time** when the tests take numbers from sequences or post: calls sent together waited on each other's locks until all of them timed out, and a call that dies leaves the rows of its `TestTransactionMode::None` classes behind (both observed on 10.0.49 UDEs). Don't run the contract suite at the same time either. Work that takes longer than a call can wait for belongs in a batch job you poll (`xpp-batch-jobs`).
- The reply is a JSON string holding `{"<class>": {"passed", "failed", "tests": [{"test", "outcome", "ms", "message"}]}}`: parse it twice.

## 2. Report

Per class: passed and failed counts; per failing method: its name and message. Quote those.

- **No rows** for a class (`"tests": []`) means nothing ran: report it as **not run**, never as passed. Look for a class-level error, a class without test methods, or one that isn't built.

- **A 502 or 504 is not a result.** Report those classes as not run, warm the environment and run them once more (`fno-ude` section 5). Say in the report which ones needed the rerun.
- **One failure can cause the next ones.** A test that fails inside an open transaction can keep its rows locked; the next test's `setUp`, which deletes the same rows, then waits until the gateway gives up (observed on a 10.0.49 UDE, 2026-12-17). Read the **first** failure, fix it, and rerun before you read the others.
- **Read the whole stack trace** before you name a cause: a message cut short by the runner points at the test, not at the statement that failed.

- **Red** must fail on your assertion: not on a missing class (not built or AOS not recycled), missing data, or an error the runner raised ("is not a … SysTest class").
- **Green:** the same methods pass, and the class's other methods still pass.
- **Before done:** run every test class the module has, not just the new one, and compare with the result before your change.

## 3. Why not SysTestConsole

On F&O 10.0.46 the console runner is `<PLD>\bin\SysTestConsole.17.0.exe` (`/test:<Class> /xml:<file> /unattended`). On the dev VM it fails three ways:

1. `System.ValueTuple` 4.0.3.0 isn't in `<PLD>\bin` (only in `bin\ModelUtilDlls` and the web root). A host AppDomain with its own config and a `codeBase` got past that.
2. Its config points at another machine's database and SQL login. A private copy of the config with the AOS `web.config`'s `DataAccess.*` and `Common.BinDir` settings got past that.
3. Then the process dies with `0xC0000409` (stack buffer overrun) in `ucrtbase.dll`, with no .NET error, also on a thread with a 16 MB stack.

A real fix for 1 means adding files to Microsoft's `bin` folder: don't, unless the VM's owner says so. Visual Studio's Test Explorer runs tests on the VM over RDP but can't be scripted from an agent. The MCP's `run_systest_class` (1.21.0) looks only for `SysTestConsole.exe` and `SysTestRunner.exe`, so it reports "Neither … found" on 10.0.46.
