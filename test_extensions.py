import unittest
from extensions import ats_link,postings,structured_job,normalize,prefilter,Page

class ExtraTests(unittest.TestCase):
    def test_link(self):
        self.assertEqual(ats_link("https://jobs.lever.co/acme/123"),("lever","acme"))
        self.assertEqual(ats_link("https://adobe.wd5.myworkdayjobs.com/en-US/external_experienced"),("workday","adobe.wd5.external_experienced"))
        self.assertIsNone(ats_link("https://fake.example/jobs.lever.co/acme"))
    def test_json_graph(self):
        self.assertEqual(len(list(postings({"@graph":[{"@type":"JobPosting"},{"@type":"Organization"}]}))),1)
    def test_page(self):
        p=Page();p.feed('<script type="application/ld+json">{"@type":"JobPosting"}</script><a href="/job/123">job</a>')
        self.assertEqual(p.links,["/job/123"]); self.assertEqual(len(p.json),1)
    def test_india(self):
        j=normalize("workable","acme","Acme","Software Engineer","Bengaluru, India","remote","3 years of professional software development experience. Java.","https://apply.workable.com/acme/j/X/")
        self.assertEqual(j["eligibility"],"India location");self.assertEqual(j["experience"],"Match")
    def test_foreign(self):
        self.assertIsNone(normalize("workable","acme","Acme","Software Engineer","US only","remote","3 years of experience","https://example.com/job"))
    def test_aggregator(self):
        j=normalize("jobicy","dev","Acme","Software Engineer","Remote","remote","3 years of professional experience","https://jobicy.com/jobs/123",source="Jobicy")
        self.assertEqual(j["eligibility"],"Unverified"); self.assertFalse(j["directEmployer"])
    def test_structured(self):
        j=structured_job("Acme","demo",{"@type":"JobPosting","title":"Software Engineer","description":"3 years of professional experience","jobLocationType":"TELECOMMUTE","applicantLocationRequirements":{"@type":"Country","name":"India"},"datePosted":"2026-12-01","url":"/job/123"},"https://example.com/careers","https://example.com/careers")
        self.assertEqual(j["eligibility"],"India location");self.assertEqual(j["posted"],"2026-12-01")
    def test_prefilter(self):
        self.assertTrue(prefilter("Software Engineer","Bengaluru"));self.assertFalse(prefilter("Recruiter","India"))

if __name__=="__main__": unittest.main()
