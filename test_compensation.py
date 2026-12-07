import unittest
from compensation import extract

class CompensationTests(unittest.TestCase):
    def test_lpa(self):
        x=extract("greenhouse",{},"Salary: 20–30 LPA")[0]
        self.assertEqual((x["min"],x["max"],x["currency"],x["period"]),(2000000,3000000,"INR","year"))
    def test_rupee_month(self):
        x=extract("greenhouse",{},"Base salary ₹1,00,000 - ₹1,50,000 per month")[0]
        self.assertEqual((x["min"],x["max"],x["period"]),(100000,150000,"month"))
    def test_dollar_ambiguous(self):
        x=extract("greenhouse",{},"Salary $100k–$150k annually")[0]
        self.assertEqual(x["currency"],"$ (unspecified)")
    def test_usd(self):
        x=extract("greenhouse",{},"Base salary USD 100,000 to 140,000 per year")[0]
        self.assertEqual((x["min"],x["max"],x["currency"]),(100000,140000,"USD"))
    def test_no_guess(self):
        self.assertEqual(extract("greenhouse",{},"3-4 years of experience. Competitive salary."),[])
    def test_benefits(self):
        self.assertEqual(extract("greenhouse",{},"Compensation includes a referral bonus of USD 1,000"),[])
    def test_lever(self):
        x=extract("lever",{"salaryRange":{"min":100,"max":200,"currency":"USD","interval":"per-hour"}}, "Salary INR 10 LPA")[0]
        self.assertEqual((x["min"],x["period"],x["source"]),(100,"hour","Structured"))
    def test_ashby_salary_only(self):
        x=extract("ashby",{"compensation":{"summaryComponents":[{"compensationType":"EquityPercentage","minValue":1,"maxValue":2},{"compensationType":"Salary","currencyCode":"INR","interval":"1 YEAR","minValue":2000000,"maxValue":3000000}]}},"")
        self.assertEqual(len(x),1);self.assertEqual(x[0]["currency"],"INR")
    def test_jobicy(self):
        x=extract("jobicy",{"salaryMin":100000,"salaryMax":120000,"salaryCurrency":"USD","salaryPeriod":"annual"},"")[0]
        self.assertEqual(x["period"],"year")
    def test_schema(self):
        x=extract("custom",{"baseSalary":{"currency":"INR","value":{"minValue":2000000,"maxValue":3000000,"unitText":"YEAR"}}},"")[0]
        self.assertEqual(x["kind"],"Base salary")
    def test_unknown_period(self):
        self.assertEqual(extract("greenhouse",{},"Salary INR 300000")[0]["period"],"unspecified")
    def test_invalid_range(self):
        self.assertEqual(extract("lever",{"salaryRange":{"min":500,"max":100,"currency":"USD","interval":"year"}},""),[])

    def test_equipment_not_salary(self):
        self.assertEqual(extract("greenhouse",{},"Equipment; we'll provide you with the equipment you need to be successful and a one-time $500 (USD) stipend for your initial office/desk setup"),[])
    def test_heading_stipend(self):
        self.assertEqual(extract("greenhouse",{},"Compensation\nOne-time USD 500 equipment stipend"),[])
