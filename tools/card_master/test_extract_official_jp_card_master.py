import tempfile, unittest
from pathlib import Path
from extract_official_jp_card_master import load_ids, merge
from pilot_official_jp_card_details import parse_card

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


    def test_basic_energy_without_number_is_not_flagged_as_missing(self):
        html = '<h1>基本草エネルギー</h1><div class="LeftBox"><img src="/card_images/large/SV1/000001_P_ENERGY.jpg" alt="基本草エネルギー"></div>'
        card, products, campaigns, purchases, flags = parse_card("1", html)
        self.assertEqual(card["card_number_status"], "not_applicable_candidate")
        self.assertEqual(card["product_link_status"], "not_found_on_detail_page")
        self.assertNotIn("card_number_missing_on_non_basic_energy", flags)
        self.assertNotIn("product_link_not_found_on_detail_page", flags)

    def test_non_energy_without_number_remains_reviewable(self):
        html = '<h1>ピカチュウ</h1><div class="LeftBox"><img src="/card_images/large/SV1/000002_P_PIKACHU.jpg" alt="ピカチュウ"></div>'
        card, products, campaigns, purchases, flags = parse_card("2", html)
        self.assertEqual(card["card_number_status"], "not_found_in_left_box")
        self.assertIn("card_number_missing_on_non_basic_energy", flags)
        self.assertEqual(card["product_link_status"], "not_found_on_detail_page")
        self.assertNotIn("product_link_not_found_on_detail_page", flags)

if __name__=="__main__": unittest.main()
