from django.test import SimpleTestCase
from unittest.mock import MagicMock, patch
from studies.logic.sentence_gen import SentenceGenerator, SentencesResponse, SentencePair

class SentenceGeneratorTest(SimpleTestCase):
    def test_score_puzzle_config(self):
        # Config: known=0, unknown=-4, target_char=+1, target_word=+4
        # (This matches study_find_words logic)
        
        known_chars = {'我', '爱', '你'}
        target_chars = {'中', '国'}
        target_words = {'中国'}
        
        gen = SentenceGenerator(
            known_chars=known_chars.union(target_chars), # logic passes allowed_chars which includes target
            target_chars=target_chars,
            target_words=target_words,
            reward_known_char=0.0,
            penalty_unknown_char=-4.0
        )
        
        # Sentence: "我爱中国"
        # '我' (known, not target) -> 0
        # '爱' (known, not target) -> 0
        # '中' (known, target) -> 0 (base) + 1 (target) = 1
        # '国' (known, target) -> 0 (base) + 1 (target) = 1
        # "中国" (word) -> +4
        # Total: 1 + 1 + 4 = 6
        
        score, unknown = gen._calculate_score("我爱中国")
        self.assertEqual(score, 6.0)
        self.assertEqual(unknown, [])

        # Sentence with unknown char 'X'
        # 'X' -> -4
        # Total: 6 - 4 = 2
        score, unknown = gen._calculate_score("我爱中国X")
        self.assertEqual(score, 2.0)
        self.assertEqual(unknown, ['X'])

    def test_score_vocab_config(self):
        # Config: known=+1, unknown=-4 (matches sentence_gen logic)
        known_chars = {'我', '爱', '你'}
        
        gen = SentenceGenerator(
            known_chars=known_chars,
            reward_known_char=1.0,
            penalty_unknown_char=-4.0
        )
        
        # Sentence: "我爱你"
        # 3 known chars -> 3 * 1 = 3
        score, unknown = gen._calculate_score("我爱你")
        self.assertEqual(score, 3.0)
        self.assertEqual(unknown, [])
        
        # Sentence: "我爱你X"
        # 3 known -> 3
        # 1 unknown -> -4
        # Total: -1
        score, unknown = gen._calculate_score("我爱你X")
        self.assertEqual(score, -1.0)
        self.assertEqual(unknown, ['X'])

    @patch('studies.logic.sentence_gen.genai.Client')
    def test_retry_accumulation(self, mock_client_cls):
        # Test that forbidden chars are accumulated and passed to prompt on retry
        
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        
        # Setup:
        # Attempt 1 returns "BadChar" (score low due to 'Bad')
        # Attempt 2 returns "GoodOne"
        
        known_chars = {'G', 'o', 'd', 'n', 'e'}
        gen = SentenceGenerator(
            known_chars=known_chars,
            # Strict scoring to force fail
            reward_known_char=1.0,
            penalty_unknown_char=-100.0 
        )
        
        # Mock responses
        # We need to simulate .parsed access
        
        mock_resp1 = MagicMock()
        mock_resp1.parsed = SentencesResponse(sentences=["BadChar"])
        
        mock_resp2 = MagicMock()
        mock_resp2.parsed = SentencesResponse(sentences=["GoodOne"])
        
        mock_client.models.generate_content.side_effect = [mock_resp1, mock_resp2]
        
        # Call internal method to test loop
        result = gen._generate_candidates("Prompt", SentencesResponse, min_score=0, retries=2)
        
        # Verify result is the good one
        self.assertEqual(result.sentences, ["GoodOne"])
        
        # Verify calls
        self.assertEqual(mock_client.models.generate_content.call_count, 2)
        
        # Check call arguments for 2nd attempt
        args, kwargs = mock_client.models.generate_content.call_args_list[1]
        content = kwargs['contents']
        
        # Should contain forbidden chars 'B', 'a', 'r', 'C', 'h' (from "BadChar")
        # 'a' (known is empty above? No, known={'G','o','d','n','e'})
        # 'B', 'a', 'd', 'C', 'h', 'a', 'r'
        # 'a' is not in known? 'd' is in known?
        # known: G, o, d, n, e.
        # "BadChar":
        # B -> unknown
        # a -> unknown
        # d -> known
        # C -> unknown
        # h -> unknown
        # a -> unknown
        # r -> unknown
        # So forbidden should have B, a, C, h, r
        
        self.assertIn("请不要使用以下生字", content)
        self.assertIn("B", content)
        # Order is not guaranteed for set join, but char should be present
