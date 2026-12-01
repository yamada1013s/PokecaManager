import tempfile, unittest
from pathlib import Path
from extract_official_jp_card_master import load_ids, merge

class BatchExtractionTests(unittest.TestCase):
    def test_merge_deduplicates_composite_keys(self):
        old=[{"official_card_id":"10","normalized_url":"u1","label":"old"}]
        new=[{"official_card_id":"10","normalized_url":"u1","label":"new"},{"official_card_id":"10","normalized_url":"u2","label":"second"}]
        result=merge(old,new,("official_card_id","normalized_url"))
        self.assertEqual(len(result),2); self.assertEqual(result[0]["label"],"new")
    def test_rejects_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ids.csv"; p.write_text("official_card_id\n1\n1\n",encoding="utf-8")
            with self.assertRaises(ValueError): load_ids(p)
    def test_reads_discovery_csv(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ids.csv"; p.write_text("official_card_id\n1\n2\n",encoding="utf-8")
            self.assertEqual(load_ids(p),["1","2"])

if __name__=="__main__": unittest.main()
