import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from direct_employers import nasdaq_symbols, ivv_symbols, annotate_jobs, workday_jobs, smart_jobs, BOARD_RESULTS
from fetch_executive_jobs import make_job, dedupe

class DirectTests(unittest.TestCase):
    def test_nasdaq(self):
        data=b"Symbol|Security Name|Test Issue|ETF\nABC|Example|N|N\nXYZ|ETF|N|Y\nTEST|Test|Y|N\n"
        self.assertEqual(nasdaq_symbols(data),{"ABC"})
    def test_ivv(self):
        self.assertEqual(ivv_symbols(b"header\nTicker,Name,Asset Class\nABC,Example,Equity\nUSD,US Dollar,Cash\n"),{"ABC"})
    def test_labels(self):
        job=make_job(title="Chief Information Security Officer",company="Example",location="New York, NY",
                     url="https://example.com/job/1",source="Workday",ticker="ABC")
        self.assertEqual(job["sourceType"],"direct")
        annotate_jobs([job],{"Nasdaq-listed":{"ABC"}})
        self.assertEqual(job["marketGroups"],["Nasdaq-listed"])
        other=make_job(title=job["title"],company=job["company"],location=job["location"],
                       url="https://example.com/other",source="Himalayas")
        self.assertEqual(dedupe([other,job])[0]["sourceType"],"direct")
        self.assertIsNone(make_job(title=job["title"],company=job["company"],location=job["location"],
                                  url="http://example.com/unsafe",source="Workday"))
    def test_workday_mock(self):
        BOARD_RESULTS.clear()
        def post(*args):
            return {"jobPostings":[{"externalPath":"/job/USA/CISO-1","title":"Chief Information Security Officer",
                                    "locationsText":"USA - New York, NY"}]}
        rows=workday_jobs(make_job,lambda _:None,"test",1,post=post)
        self.assertEqual(len(rows),4)
        self.assertTrue(all(r["url"].startswith("https://") for r in rows))
        self.assertEqual(len(BOARD_RESULTS),4)
    def test_smart_mock(self):
        def get(url):
            if "?" not in url:
                return {"postingUrl":"https://jobs.smartrecruiters.com/example/example"}
            return {"content":[{"id":"abc","name":"Chief Information Security Officer",
                                "location":{"country":"US","city":"NYC","region":"NY"}}]}
        self.assertEqual(len(smart_jobs(get,make_job,lambda _:None)),5)
if __name__=="__main__":
    unittest.main()
