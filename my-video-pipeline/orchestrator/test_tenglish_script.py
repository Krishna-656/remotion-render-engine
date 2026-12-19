from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from orchestrator.tenglish_script import (
    BANNED_WORDS,
    generate_tenglish_script,
    lint_tenglish_script,
)


class TestTenglishLinter(unittest.TestCase):
    def setUp(self) -> None:
        # A valid, natural 6-beat Tenglish script with 135 words, short sentences, and closing question
        self.valid_script = """Aagandi. Uber mee cab kosam anni drivers ni check cheyyadu. Aa trick telusa?

Varsham raatri cab kosam wait chesthunte, map lo chinna car kaduluthunte relief kada? Kani aa ten seconds venuka pedda game nadusthundi.

Driver phone four seconds ki okasari GPS ping pamputhundi. Lakshala pings ni normal database lo rasthe, system seconds lo kuppakuluthundi.

Anduke Uber city ni chinna hexagon tiles ga kosesthundi. Meeru book chesthe, mee hexagon lo unna drivers ni matrame chusthundi. Library lo book vethikinattu direct ga velthundi.

Aa car map lo konchem jump avvadam chusaru kada? Adi bug kaadu. Four seconds delay ni smooth ga chupinche design trick.

Next time aa chinna dot kaduluthunte gurthupettukondi. Adi hexagon puzzle lo mee kosam kadilina oka piece. Mee city lo cab dorakaka eppudaina frustrate ayyara? Comments lo cheppandi."""

    def test_valid_script_passes_all_checks(self) -> None:
        res = lint_tenglish_script(self.valid_script, min_words=130, max_words=150, address="meeru")
        self.assertTrue(res.passed, f"Errors: {res.errors}")
        self.assertEqual(res.paragraph_count, 6)
        self.assertEqual(len(res.errors), 0)

    def test_paragraph_count_mismatch(self) -> None:
        # Only 5 paragraphs
        paras = self.valid_script.split("\n\n")
        fewer_paras = "\n\n".join(paras[:5])
        res = lint_tenglish_script(fewer_paras, min_words=100, max_words=150, address="meeru")
        self.assertFalse(res.passed)
        self.assertTrue(any("Expected exactly 6 paragraphs" in err for err in res.errors))

    def test_word_count_limits_with_tolerance(self) -> None:
        # 130 words with +/-10% gives [117, 165]
        res_low = lint_tenglish_script(self.valid_script, min_words=200, max_words=250)
        self.assertFalse(res_low.passed)
        self.assertTrue(any("Word count too low" in err for err in res_low.errors))

        res_high = lint_tenglish_script(self.valid_script, min_words=50, max_words=60)
        self.assertFalse(res_high.passed)
        self.assertTrue(any("Word count too high" in err for err in res_high.errors))

    def test_banned_words_detection(self) -> None:
        for bad_word in ["mariyu", "yokka", "dwara", "rey", "pramukhamaina"]:
            bad_script = self.valid_script.replace("Aagandi.", f"Aagandi {bad_word}.")
            res = lint_tenglish_script(bad_script)
            self.assertFalse(res.passed)
            self.assertTrue(
                any("banned bookish/disallowed words" in err and bad_word in err for err in res.errors)
            )

    def test_pronoun_consistency(self) -> None:
        # Address is meeru, but contains nuvvu
        bad_meeru = self.valid_script.replace("Meeru book chesthe", "Nuvvu book chesthe")
        res = lint_tenglish_script(bad_meeru, address="meeru")
        self.assertFalse(res.passed)
        self.assertTrue(any("forbidden informal pronouns" in err for err in res.errors))

        # Address is nuvvu, but contains meeru
        bad_nuvvu = self.valid_script.replace("Meeru book chesthe", "Nuvvu book chesthe")
        res2 = lint_tenglish_script(bad_nuvvu, address="nuvvu")
        self.assertFalse(res2.passed)
        self.assertTrue(any("forbidden formal pronouns" in err for err in res2.errors))

    def test_formatting_violations(self) -> None:
        # Ellipses
        res_ellipses = lint_tenglish_script(self.valid_script.replace("Aagandi.", "Aagandi..."))
        self.assertFalse(res_ellipses.passed)
        self.assertTrue(any("Ellipses" in err for err in res_ellipses.errors))

        # Quotes
        res_quotes = lint_tenglish_script(self.valid_script.replace("trick", '"trick"'))
        self.assertFalse(res_quotes.passed)
        self.assertTrue(any("Quotes" in err for err in res_quotes.errors))

        # Brackets
        res_brackets = lint_tenglish_script(self.valid_script.replace("GPS", "(GPS)"))
        self.assertFalse(res_brackets.passed)
        self.assertTrue(any("Brackets" in err for err in res_brackets.errors))

        # Markdown headings or beats
        res_heading = lint_tenglish_script("Beat 1: " + self.valid_script)
        self.assertFalse(res_heading.passed)
        self.assertTrue(any("headings or labels" in err for err in res_heading.errors))

        # Emojis
        res_emoji = lint_tenglish_script(self.valid_script + " 🔥")
        self.assertFalse(res_emoji.passed)
        self.assertTrue(any("Emojis" in err for err in res_emoji.errors))

    def test_sentence_length_limits(self) -> None:
        # Sentence over 16 words is a hard error
        long_sent = "One two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen."
        paras = self.valid_script.split("\n\n")
        paras[0] = long_sent
        script_with_long = "\n\n".join(paras)
        res = lint_tenglish_script(script_with_long)
        self.assertFalse(res.passed)
        self.assertTrue(any("exceeds 16 words" in err for err in res.errors))

        # Sentence with 15 words is a warning (passed is still True unless errors exist)
        fifteen_words = "One two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen."
        paras[0] = fifteen_words
        script_fifteen = "\n\n".join(paras)
        res_warn = lint_tenglish_script(script_fifteen, min_words=100, max_words=200)
        self.assertTrue(res_warn.passed)
        self.assertTrue(any("exceeds 14 words" in w for w in res_warn.warnings))

    def test_missing_question_mark_in_last_paragraph(self) -> None:
        paras = self.valid_script.split("\n\n")
        paras[-1] = paras[-1].replace("?", ".")
        script_no_q = "\n\n".join(paras)
        res = lint_tenglish_script(script_no_q)
        self.assertFalse(res.passed)
        self.assertTrue(any("must contain a question mark" in err for err in res.errors))


class TestTenglishGenerator(unittest.TestCase):
    @patch("orchestrator.tenglish_script.call_gemini_text")
    @patch("orchestrator.tenglish_script.get_api_keys", return_value=["test-key"])
    def test_generation_returns_immediately_on_first_pass_clean(
        self, mock_keys: MagicMock, mock_call: MagicMock
    ) -> None:
        valid_script = """Aagandi. Uber mee cab kosam anni drivers ni check cheyyadu. Aa trick telusa?

Varsham raatri cab kosam wait chesthunte, map lo chinna car kaduluthunte relief kada? Kani aa ten seconds venuka pedda game nadusthundi.

Driver phone four seconds ki okasari GPS ping pamputhundi. Lakshala pings ni normal database lo rasthe, system seconds lo kuppakuluthundi.

Anduke Uber city ni chinna hexagon tiles ga kosesthundi. Meeru book chesthe, mee hexagon lo unna drivers ni matrame chusthundi. Library lo book vethikinattu direct ga velthundi.

Aa car map lo konchem jump avvadam chusaru kada? Adi bug kaadu. Four seconds delay ni smooth ga chupinche design trick.

Next time aa chinna dot kaduluthunte gurthupettukondi. Adi hexagon puzzle lo mee kosam kadilina oka piece. Mee city lo cab dorakaka eppudaina frustrate ayyara? Comments lo cheppandi."""

        mock_call.return_value = valid_script
        script, lint = generate_tenglish_script("Uber", api_keys=["fake-key"])

        self.assertTrue(lint.passed)
        self.assertEqual(mock_call.call_count, 1)

    @patch("orchestrator.tenglish_script.call_gemini_text")
    @patch("orchestrator.tenglish_script.get_api_keys", return_value=["test-key"])
    def test_generation_triggers_repair_when_lint_fails(
        self, mock_keys: MagicMock, mock_call: MagicMock
    ) -> None:
        script_with_banned = """Aagandi. Mariyu Uber mee cab kosam anni drivers ni check cheyyadu. Aa trick telusa?

Varsham raatri cab kosam wait chesthunte, map lo chinna car kaduluthunte relief kada? Kani aa ten seconds venuka pedda game nadusthundi.

Driver phone four seconds ki okasari GPS ping pamputhundi. Lakshala pings ni normal database lo rasthe, system seconds lo kuppakuluthundi.

Anduke Uber city ni chinna hexagon tiles ga kosesthundi. Meeru book chesthe, mee hexagon lo unna drivers ni matrame chusthundi. Library lo book vethikinattu direct ga velthundi.

Aa car map lo konchem jump avvadam chusaru kada? Adi bug kaadu. Four seconds delay ni smooth ga chupinche design trick.

Next time aa chinna dot kaduluthunte gurthupettukondi. Adi hexagon puzzle lo mee kosam kadilina oka piece. Mee city lo cab dorakaka eppudaina frustrate ayyara? Comments lo cheppandi."""

        cleaned_script = script_with_banned.replace("Mariyu ", "")

        # Call 1 returns script with 'mariyu', Call 2 (repair) returns clean script
        mock_call.side_effect = [script_with_banned, cleaned_script]

        script, lint = generate_tenglish_script("Uber", api_keys=["fake-key"])

        self.assertEqual(mock_call.call_count, 2)
        # Verify call 2 used temperature 0.3
        self.assertEqual(mock_call.call_args_list[1].kwargs.get("temperature"), 0.3)
        self.assertTrue(lint.passed)
        self.assertNotIn("mariyu", script)

    def test_lint_unicode_telugu_and_codemixed_modes(self) -> None:
        pure_telugu = "\n\n".join([
            "ఒక చిన్న గ్రామంలో రవి అనే యువకుడు ఉండేవాడు. ప్రతిరోజూ రాత్రి అందరూ నిద్రపోయాక తను కొత్త ఆలోచనలతో ప్రయోగాలు చేసేవాడు. ఒక చిన్న ఆలోచన చాలు కదా?",
            "రవి దగ్గర పెద్ద వనరులు లేకపోయినా తను ఎప్పుడూ ఆగిపోలేదు. ప్రతి రాత్రి దీపం వెలుతురులో కూర్చుని తన పనిని శ్రద్ధగా పూర్తి చేసేవాడు. కష్టం ఎప్పుడూ వృథా కాదు.",
            "చాలామంది పెద్ద సౌకర్యాలు ఉంటేనే విజయం వస్తుందని అనుకుంటారు. కానీ ఆ ఆలోచన వల్లే ఎన్నో మంచి ప్రయత్నాలు మధ్యలోనే ఆగిపోతాయి. నిజానికి అది తప్పు.",
            "ఒక చిన్న పరికరం తయారు చేయడానికి తను ఎన్నో రోజులు కష్టపడ్డాడు. చివరికి ఒక్క రాత్రిలోనే ఆ పరికరం ఊరంతా ప్రసిద్ధి చెందింది. అందరూ ఆశ్చర్యపోయారు.",
            "అప్పుడు రవికి ఒక గొప్ప సత్యం అర్థమైంది. మన దగ్గర బలమైన సంకల్పం మరియు నిరంతర కృషి ఉంటే ఏ ప్రాంతం నుంచైనా విజయం సాధించవచ్చు. అదే అసలైన రహస్యం.",
            "మీరు కూడా కొత్తగా ఏదైనా ప్రయత్నించాలని అనుకుంటున్నారా? మీ ఆలోచనను కింద కామెంట్లలో తప్పకుండా పంచుకోండి.",
        ])
        res_pure = lint_tenglish_script(
            pure_telugu, min_words=100, max_words=180, script_mode="telugu_unicode"
        )
        self.assertTrue(res_pure.passed, msg=f"Errors: {res_pure.errors}")

        codemixed = "\n\n".join([
            "ఒక చిన్న village లో రవి అనే ఒక young coder ఉండేవాడు. రోజూ night తను laptop ముందు కూర్చుని కొత్త apps build చేసేవాడు. మీకు తెలుసా?",
            "మన దగ్గర పెద్ద office లేకపోయినా సరైన idea ఉంటే చాలు. ఒకరోజు తను create చేసిన ఒక simple tool, overnight లో viral అయిపోయింది. అదే మ్యాజిక్.",
            "చాలామంది పెద్ద team లేకుండా ఏమీ చేయలేమని భయపడతారు. కానీ ఆ భయం వల్లే మంచి ideas బయటకు రావు. నిజానికి start చేయడమే ముఖ్యం.",
            "రవి తన code ని clean గా ఉంచి user problem ని solve చేశాడు. అందుకే users వెంటనే ఆ tool ని share చేయడం మొదలుపెట్టారు. వేగంగా పెరిగింది.",
            "అప్పుడు రవికి ఒక విషయం అర్థమైంది. సరైన idea మరియు consistency ఉంటే, ఏ corner నుంచైనా ప్రపంచాన్ని reach అవ్వొచ్చు. నమ్మకం ముఖ్యం.",
            "మీరు కూడా మీ laptop లో ఏదైనా side project build చేస్తున్నారా? కింద comments లో చెప్పండి.",
        ])
        res_mix = lint_tenglish_script(
            codemixed, min_words=100, max_words=180, script_mode="tenglish_unicode"
        )
        self.assertTrue(res_mix.passed, msg=f"Errors: {res_mix.errors}")

        res_pure_with_eng = lint_tenglish_script(
            codemixed, min_words=100, max_words=180, script_mode="telugu_unicode"
        )
        self.assertFalse(res_pure_with_eng.passed)

        roman_only = codemixed.replace("ఒక", "oka")
        res_no_telugu = lint_tenglish_script(
            "Hello world. " * 65 + "?", min_words=100, max_words=180, script_mode="tenglish_unicode"
        )
        self.assertFalse(res_no_telugu.passed)


if __name__ == "__main__":
    unittest.main()
