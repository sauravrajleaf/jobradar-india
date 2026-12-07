import unittest
from job_profile import evidence,employment,annotate_duplicates
from crawl import experience,SKILLS
class ProfileTests(unittest.TestCase):
    def test_requirements(self):
        p=evidence("Software Engineer","Requirements\nJava and Kafka\nNice to have\nPython",SKILLS)
        self.assertIn("Java",p["requiredSkills"]);self.assertNotIn("Python",p["requiredSkills"])
    def test_experience_range(self):
        self.assertEqual(experience("Software Engineer","5 years of professional experience",target=(2,5))[0],"Match")
        self.assertEqual(experience("Software Engineer","0–2 years of professional experience",target=(2,5))[0],"Match")
        self.assertEqual(experience("Software Engineer","6 years of professional experience",target=(2,5))[0],"Outside")
    def test_employment(self):
        self.assertEqual(employment("Software Engineer","",{"employmentType":"Full-time"}),"Full-time (contract unspecified)")
        self.assertEqual(employment("Software Engineer","This is an independent contractor role"),"Contractor")
        self.assertEqual(employment("Software Engineer","Flexible work"),"Not stated")
    def test_duplicate(self):
        rows=[dict(company="Demo",title="Software Engineer",location="India",mode="Remote",provider=p) for p in ("ashby","greenhouse")]
        self.assertEqual(annotate_duplicates(rows)[0]["duplicateCount"],2)
