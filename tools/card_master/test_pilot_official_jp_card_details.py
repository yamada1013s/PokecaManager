import unittest

from pilot_official_jp_card_details import parse_card


class ParseCardTests(unittest.TestCase):
    def test_numeric_card_number(self):
        html = """
        <h1>ルンパッパ</h1>
        <div class="LeftBox">008 / 096 No.272 イラストレーター Test</div>
        <img alt="ルンパッパ" src="/assets/images/card_images/large/DPt1-B/021079_P_RUNPAPPA.jpg">
        """
        card, products, campaigns, purchases, review = parse_card("21079", html)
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
        card, _, _, _, review = parse_card("28366", html)
        self.assertEqual(card["card_number"], "178 / BW-P")
        self.assertEqual(card["card_number_status"], "found")
        self.assertNotIn("card_number_missing_or_exception", review)

    def test_number_absent_is_explicitly_unresolved(self):
        html = """
        <h1>基本草エネルギー</h1>
        <div class="LeftBox">基本草エネルギー イラストレーター Test</div>
        """
        card, _, _, _, review = parse_card("1", html)
        self.assertEqual(card["card_number"], "")
        self.assertEqual(card["card_number_status"], "not_applicable_candidate")
        self.assertNotIn("card_number_missing_on_non_basic_energy", review)

    def test_illustrator_search_link_is_not_a_product(self):
        html = """
        <h1>ルンパッパ</h1>
        <div class="LeftBox">イラストレーター
          <a href="/card-search/index.php?regulation_illust=all&illust=Kagemaru%20Himeno">Kagemaru Himeno</a>
        </div>
        """
        _, products, campaigns, purchases, _ = parse_card("21079", html)
        self.assertEqual(products, [])
        self.assertEqual(campaigns, [])
        self.assertEqual(purchases, [])

    def test_campaign_is_separate_from_product(self):
        html = """
        <h1>バッフロン</h1>
        <a href="/card-search/index.php?regulation_detail=all&pg=10305">「プラズマゲイル」発売記念キャンペーン</a>
        """
        _, products, campaigns, purchases, _ = parse_card("28366", html)
        self.assertEqual(products, [])
        self.assertEqual(len(campaigns), 1)
        self.assertIn("キャンペーン", campaigns[0]["campaign_name"])

    def test_multiple_product_links_are_preserved(self):
        html = """
        <h1>オンバーンex</h1>
        <div class="LeftBox">113 / 175</div>
        <a href="/ex/svm/">スタートデッキGenerations</a>
        <a href="/ex/svm">スタートデッキ Generations</a>
        <a href="/ex/svm/">スタートデッキGenerations</a>
        """
        card, products, campaigns, purchases, review = parse_card("46567", html)
        self.assertEqual(len(products), 1)
        self.assertEqual(products[0]["normalized_url"], "https://www.pokemon-card.com/ex/svm")
        self.assertNotIn("multiple_product_links_review", review)
        self.assertEqual(campaigns, [])
        self.assertEqual({p["official_card_id"] for p in products}, {"46567"})


    def test_purchase_link_with_utm_campaign_is_not_a_campaign(self):
        html = """
        <h1>リザード</h1>
        <a href="https://www.pokemoncenter-online.com/?p_cd=4521329226583&amp;utm_campaign=pcg_start&amp;utm_source=pcg">ポケモンセンターオンラインでの購入はこちら</a>
        """
        _, products, campaigns, purchases, _ = parse_card("35041", html)
        self.assertEqual(products, [])
        self.assertEqual(campaigns, [])
        self.assertEqual(len(purchases), 1)
        self.assertIn("pokemoncenter-online.com", purchases[0]["purchase_url"])
        self.assertIn("utm_campaign", purchases[0]["purchase_url"])


if __name__ == "__main__":
    unittest.main()
