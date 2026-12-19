from html import escape
from pathlib import Path
from xml.etree import ElementTree


RESULTS = Path(__file__).with_name("pytest_results.xml")
REPORT = Path(__file__).with_name("exception_evidence.html")
SCENARIOS = {
    "E01": ("Database failure during ticket creation", "test_e01_database_failure_during_ticket_creation"),
    "E02": ("Database failure during ticket retrieval", "test_e02_database_failure_during_ticket_retrieval"),
    "E03": ("Unexpected exception during ticket update", "test_e03_unexpected_exception_during_ticket_update"),
    "E04": ("Unexpected exception during ticket deletion", "test_e04_unexpected_exception_during_ticket_deletion"),
    "E05": ("Mocked dependency raises an exception", "test_e05_mocked_exception_returns_safe_server_error"),
    "E06": ("Database session or dependency failure", "test_e06_database_dependency_failure_is_handled"),
}


def main() -> None:
    suite = ElementTree.parse(RESULTS).getroot().find("testsuite")
    if suite is None:
        raise SystemExit("No Pytest testsuite found in the JUnit results.")
    cases = {case.attrib["name"]: case for case in suite.findall("testcase")}
    failures = int(suite.attrib.get("failures", 0)) + int(suite.attrib.get("errors", 0))
    summary = f"{suite.attrib.get('tests', '0')} tests; {failures} failures or errors"
    articles = []
    for scenario_id, (description, test_name) in SCENARIOS.items():
        case = cases.get(test_name)
        if case is None:
            status = "NOT FOUND"
            duration = ""
        else:
            status = "FAIL" if case.find("failure") is not None or case.find("error") is not None else "PASS"
            duration = f"{float(case.attrib.get('time', 0)):.3f}s"
        articles.append(
            f'<article class="scenario" id="{scenario_id}">'
            f'<span class="scenario-id">{scenario_id}</span>'
            f'<span class="status">{status}</span>'
            f'<h2>{escape(description)}</h2>'
            f'<p class="test-name">{escape(test_name)}</p>'
            f'<p class="detail">Pytest result from <code>pytest_results.xml</code> · {duration}</p>'
            "</article>"
        )
    report = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Controlled Exception Test Evidence</title>
<style>
body{font:16px/1.5 sans-serif;margin:32px;color:#17212b;background:#f2f5f7}
header{margin:0 auto 24px;max-width:900px}h1{font-size:26px;margin:0 0 6px}header p{margin:0;color:#52616b}
main{max-width:900px;margin:auto}.scenario{position:relative;background:#fff;border:1px solid #ccd5dc;border-left:6px solid #16825d;border-radius:4px;padding:20px 24px;margin:16px 0}
.scenario-id{font-weight:700;color:#1b3d58}.status{float:right;color:#126346;font-weight:700}
h2{font-size:19px;margin:10px 0}.test-name{font-family:monospace;font-size:14px;margin:8px 0}.detail{color:#52616b;font-size:13px;margin:0}
</style></head><body><header><h1>Controlled Exception Test Evidence</h1>
<p>Generated from the Pytest JUnit results. Suite summary: """ + escape(summary) + """.</p></header>
<main>""" + "".join(articles) + """</main></body></html>"""
    REPORT.write_text(report, encoding="utf-8")
    print(f"Wrote {REPORT} from {RESULTS}")


if __name__ == "__main__":
    main()