import unittest
from crawl import geography,experience,normalize,date
class Filters(unittest.TestCase):
    def test_india_remote(self): self.assertEqual(geography('India - Remote','','')[0:2],('Remote','India location'))
    def test_us_remote(self): self.assertIsNone(geography('Remote - United States','','')[0])
    def test_remote_unknown(self): self.assertEqual(geography('Remote','','')[1],'Unverified')
    def test_ambiguous_apac(self): self.assertEqual(geography('Remote - APAC','','')[1],'Unverified')
    def test_worldwide(self): self.assertEqual(geography('Remote worldwide','','')[1],'Worldwide stated')
    def test_india_explicit(self): self.assertEqual(geography('Remote','','Candidates must be based in India.')[1],'India stated')
    def test_india_excluded(self): self.assertIsNone(geography('Remote worldwide','','Remote, excluding India')[0])
    def test_restriction(self): self.assertIsNone(geography('India - Remote','','Candidates must be based in the US')[0])
    def test_hybrid(self): self.assertEqual(geography('Bengaluru, India','hybrid','')[0],'Hybrid')
    def test_office(self): self.assertEqual(geography('Pune, India','on-site','')[0],'On-site')
    def test_unknown_mode(self): self.assertEqual(geography('Pune, India','','')[0],'Unspecified')
    def test_range(self): self.assertEqual(experience('Software Engineer','3–5 years of professional software engineering experience')[:3],('Match',3,5))
    def test_plus(self): self.assertEqual(experience('Software Engineer','4+ years of professional experience')[:2],('Match',4))
    def test_senior_req(self): self.assertEqual(experience('Software Engineer','6+ years of professional software development experience\n3 years of experience with Java')[0],'Outside')
    def test_junior_req(self): self.assertEqual(experience('Software Engineer','0–2 years of professional experience')[0],'Outside')
    def test_unknown(self): self.assertEqual(experience('Software Engineer','Founded 10 years ago.')[0],'Unknown')
    def test_posted_vs_updated(self):
        j=normalize('greenhouse','Example','example',{'id':123,'title':'Software Engineer','location':{'name':'India - Remote'},'absolute_url':'https://example.com/jobs/123','updated_at':'2026-12-06','content':'<p>3+ years of professional software engineering experience. Java, Spring Boot.</p>'})
        self.assertIsNone(j['posted']);self.assertEqual(j['updated'],'2026-12-06');self.assertIn('Spring Boot',j['skills'])
    def test_date(self): self.assertEqual(date('2026-12-06T12:00:00Z'),'2026-12-06')
if __name__=='__main__': unittest.main()
