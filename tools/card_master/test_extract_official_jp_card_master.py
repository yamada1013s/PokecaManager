import tempfile, unittest
from pathlib import Path
from extract_official_jp_card_master import load_ids, merge, remove_resolved_errors
from pilot_official_jp_card_details import parse_card

class BatchExtractionTests(unittest.TestCase):
    def test_successful_retry_removes_stale_error(self):
        errors=[{"official_card_id":"1000","error":"timeout","attempts":"3"},
                {"official_card_id":"1001","error":"timeout","attempts":"3"}]
        statuses=[{"official_card_id":"1000","status":"fetched"},
                  {"official_card_id":"1001","status":"pending_retry"}]
        self.assertEqual(remove_resolved_errors(errors,statuses),[errors[1]])

    def test_dp_legacy_identifier_is_not_card_number(self):
        html='''<html><h1>ヘラクロス</h1><div class="LeftBox">DP1 DPBP#269 No.214</div>
        <img src="/assets/images/card_images/large/DP1/001000_P_HERAKUROSU.jpg" alt="ヘラクロス"></html>'''
        card, *_ = parse_card("1000", html)
        self.assertEqual(card["card_number"], "")
        self.assertEqual(card["card_number_status"], "legacy_identifier_only")
        self.assertEqual(card["legacy_card_code"], "DPBP#269")

    def test_modern_collector_number_remains_separate(self):
        html='''<html><h1>サンプル</h1><div class="LeftBox">008 / 096</div>
        <img src="/assets/images/card_images/large/SV1/000008_SAMPLE.jpg" alt="サンプル"></html>'''
        card, *_ = parse_card("99999", html)
        self.assertEqual(card["card_number"], "008 / 096")
        self.assertEqual(card["card_number_status"], "found")
        self.assertEqual(card["legacy_card_code"], "")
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
