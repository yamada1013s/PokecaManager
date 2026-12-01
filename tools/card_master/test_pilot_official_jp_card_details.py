import unittest

from pilot_official_jp_card_details import parse_card


class ParseCardTests(unittest.TestCase):
    def test_numeric_card_number(self):
        html = """
        <h1>ルンパッパ</h1>
        <div class="LeftBox">008 / 096 No.272 イラストレーター Test</div>
        <img alt="ルンパッパ" src="/assets/images/card_images/large/DPt1-B/021079_P_RUNPAPPA.jpg">
        """
        card, products, review = parse_card("21079", html)
        self.assertEqual(card["card_name_ja"], "ルンパッパ")
        self.assertEqual(card["card_number"], "008 / 096")
        self.assertEqual(card["card_number_status"], "found")
        self.assertEqual(card["image_set_code_candidate"], "DPt1-B")
        self.assertEqual(products, [])

    def test_promotional_alphabetic_denominator(self):
        html = """
        <h1>バッフロン</h1>
        <div class="LeftBox">178 / BW-P No.626 イラストレーター Test</div>
        <img alt="バッフロン" src="/assets/images/card_images/large/BWP/028366_P_BAFFURON.jpg">
        """
        card, _, review = parse_card("28366", html)
        self.assertEqual(card["card_number"], "178 / BW-P")
        self.assertEqual(card["card_number_status"], "found")
        self.assertNotIn("card_number_missing_or_exception", review)

    def test_number_absent_is_explicitly_unresolved(self):
        html = """
        <h1>基本草エネルギー</h1>
        <div class="LeftBox">基本草エネルギー イラストレーター Test</div>
        """
        card, _, review = parse_card("1", html)
        self.assertEqual(card["card_number"], "")
        self.assertEqual(card["card_number_status"], "not_found_in_left_box")
        self.assertIn("card_number_missing_or_exception", review)

    def test_multiple_product_links_are_preserved(self):
        html = """
        <h1>オンバーンex</h1>
        <div class="LeftBox">113 / 175</div>
        <a href="/ex/svm/">スタートデッキGenerations</a>
        <a href="/ex/svm">スタートデッキ Generations</a>
        <a href="/ex/svm/">スタートデッキGenerations</a>
        """
        card, products, review = parse_card("46567", html)
        self.assertEqual(len(products), 2)
        self.assertIn("multiple_product_links_review", review)
        self.assertEqual({p["official_card_id"] for p in products}, {"46567"})


if __name__ == "__main__":
    unittest.main()
