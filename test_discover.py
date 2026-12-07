import unittest
from discover import parse_directory,catalog,priority,active_keys,due_keys,discover_keys,DAY,board_of

class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.items=catalog({"greenhouse":{"Seed":"seed"}} ,parse_directory(
            "ats_vendor,company_name,board_slug,last_crawled\n"
            "lever,Seed,seed-v2,2026-08-01\n"
            "ashby,Remote,remote,2026-08-01\n"
            "greenhouse,Generic,generic,2026-08-01\n"
            "invalid,Bad,bad,2026-08-01\n"
            "greenhouse,Bad,../../bad,2026-08-01\n"))
    def test_catalog(self):
        self.assertEqual(len(self.items),4)
        self.assertTrue(self.items["greenhouse:seed"]["pinned"])
    def test_priority(self):
        self.assertEqual(priority([{"mode":"Remote","eligibility":"India location"}]),"remote")
        self.assertEqual(priority([{"mode":"Remote","eligibility":"Unverified"}]),"other")
        self.assertEqual(priority([{"mode":"Hybrid","eligibility":"India location"}]),"india")
    def test_active_verified_only(self):
        self.assertEqual(active_keys(self.items,{}),["greenhouse:seed"])
    def test_relevant_displaces_generic(self):
        h={"ashby:remote":{"last_success":1,"priority":"remote","status":"OK"},
           "greenhouse:generic":{"last_success":1,"priority":"other","status":"OK"}}
        self.assertEqual(active_keys(self.items,h,2),["greenhouse:seed","ashby:remote"])
    def test_discovery_alias_first(self):
        self.assertEqual(discover_keys(self.items,["greenhouse:seed"],{},100*DAY,1),["lever:seed-v2"])
    def test_retry_cooldown(self):
        self.assertNotIn("lever:seed-v2",discover_keys(self.items,["greenhouse:seed"],{"lever:seed-v2":{"last_checked":99*DAY}},100*DAY))
    def test_priority_interval(self):
        h={"r":{"priority":"remote","status":"OK","last_checked":10000},"i":{"priority":"india","status":"OK","last_checked":10000},"f":{"status":"Failed","last_checked":10000}}
        self.assertEqual(due_keys(["r","i","f"],h,11800),["r"])
        self.assertEqual(due_keys(["r","i","f"],h,13600),["r","i"])
    def test_oldest_due_first(self):
        h={"r":{"priority":"remote","last_checked":10000},"i":{"priority":"india","last_checked":100}}
        self.assertEqual(due_keys(["r","i"],h,20000,1),["i"])
    def test_board_id(self):
        self.assertEqual(board_of({"id":"ashby:demo:abc:def"}),"ashby:demo")

if __name__=="__main__": unittest.main()
