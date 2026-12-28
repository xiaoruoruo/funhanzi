from typing import List, Dict, Optional, Set, Tuple, Type, Any
import logging
from datetime import datetime, timezone
from google import genai
from pydantic import BaseModel

from . import fsrs
from .ai import DEFAULT_GEMINI_MODEL
from studies.models import StudyLog

logger = logging.getLogger(__name__)


class SentencesResponse(BaseModel):
    sentences: List[str]


class SentencePair(BaseModel):
    word: str
    sentence: str


class SentenceGenerator:
    """Generates sentences using Gemini with configurable scoring and retry logic."""
    
    def __init__(
        self,
        known_chars: Set[str],
        target_chars: Optional[Set[str]] = None,
        target_words: Optional[Set[str]] = None,
        reward_known_char: float = 0.0,
        penalty_unknown_char: float = -4.0,
    ):
        self.known_chars = known_chars
        self.target_chars = target_chars or set()
        self.target_words = target_words or set()
        self.reward_known_char = reward_known_char
        self.penalty_unknown_char = penalty_unknown_char
        self.client = genai.Client()

    def _calculate_score(self, sentence: str) -> Tuple[float, List[str]]:
        """Calculate sentence score and identify unknown characters."""
        score = 0.0
        unknown_chars = []
        
        # Punctuation is ignored in scoring
        punctuation = {'，', '。', '？', '！', '：', '"', '"', '、', '；', ' ', ',', '.', '?', '!', ':', '"', "'"}

        for char in sentence:
            if char in punctuation:
                continue
            
            # Reward target characters
            if char in self.target_chars:
                score += 1
            
            # Reward/penalize based on known/unknown status
            if char in self.known_chars:
                score += self.reward_known_char
            else:
                score += self.penalty_unknown_char
                unknown_chars.append(char)

        # Reward target words
        for word in self.target_words:
            if word in sentence:
                score += 4
        
        return score, unknown_chars

    def _generate_candidates(
        self, prompt: str, schema: Type[BaseModel], min_score: int, retries: int = 2
    ) -> Any:
        """Generate candidates with retry logic to avoid unknown characters."""
        best_score = -float("inf")
        best_result = None
        forbidden_chars = set()

        for attempt in range(retries):
            current_prompt = prompt
            if forbidden_chars:
                current_prompt += f"\n   - 请不要使用以下生字: {''.join(forbidden_chars)}\n"
            
            if attempt > 0:
                logger.info(f"Retry {attempt}: Forbidden chars: {forbidden_chars}")

            try:
                response = self.client.models.generate_content(
                    model=DEFAULT_GEMINI_MODEL,
                    contents=current_prompt,
                    config={
                        "response_mime_type": "application/json",
                        "response_schema": schema,
                    },
                )
                parsed_response = response.parsed
                
                # Extract sentences from response based on schema type
                candidates_to_score = []
                if isinstance(parsed_response, SentencesResponse):
                    candidates_to_score = parsed_response.sentences
                elif isinstance(parsed_response, list):
                    candidates_to_score = [item.sentence for item in parsed_response]

                # Score all candidates and accumulate forbidden characters
                for candidate in candidates_to_score:
                    score, unknown = self._calculate_score(candidate)
                    if unknown:
                        forbidden_chars.update(unknown)
                    
                    if score > best_score:
                        best_score = score
                        best_result = parsed_response

                if best_score >= min_score:
                    break

            except Exception as e:
                logger.error(f"Generation failed: {e}")
                if attempt == retries - 1 and best_result is None:
                    return None

        return best_result

    def generate_puzzle_sentence(self, words: List[str]) -> str:
        """Generate a single sentence containing multiple target words for puzzle mode."""
        words_str = ", ".join(words)
        prompt = f"""
你是一个小学语文老师。请根据以下词语：
- 词语列表: '{words_str}'

请生成5个包含部分词语的句子。
每个句子必须满足以下条件：
   - 长度在10到18个汉字。
"""
        result_obj = self._generate_candidates(prompt, SentencesResponse, min_score=6)
        
        if not result_obj:
            return "无法生成句子"

        # Select the best sentence from candidates
        best_sentence = "无法生成句子"
        best_score = -float("inf")
        
        for sentence in result_obj.sentences:
            if len(sentence) > 18:
                continue
            score, _ = self._calculate_score(sentence)
            if score > best_score:
                best_score = score
                best_sentence = sentence
        
        return best_sentence

    def generate_vocab_sentences(self, words: List[str]) -> Dict[str, str]:
        """Generate example sentences for vocabulary words."""
        if not words:
            return {}
            
        words_str = ", ".join(words)
        prompt = f"""我在给2年级的孩子准备中文生字复习，请根据以下词语：'{words_str}'，为每个词语各生成至少8个包含该词语的简单句子。"""
        
        result_obj = self._generate_candidates(prompt, list[SentencePair], min_score=4)
        
        if not result_obj:
            return {}

        # Group sentences by word
        word_to_sentences = {}
        for item in result_obj:
            if item.word not in word_to_sentences:
                word_to_sentences[item.word] = []
            word_to_sentences[item.word].append(item.sentence)
             
        # Select best sentence for each word
        best_sentences = {}
        for word in words:
            if word in word_to_sentences:
                sentences = word_to_sentences[word]
                best_sentence = sentences[0]
                best_score = -float("inf")
                
                for sentence in sentences:
                    score, _ = self._calculate_score(sentence)
                    if score > best_score:
                        best_score = score
                        best_sentence = sentence
                
                if best_score >= 4:
                    best_sentences[word] = best_sentence
                else:
                    logging.info(f"Score {best_score} too low for word {word}: {best_sentence}")

        return best_sentences


def generate_best_sentences(words: List[str], min_score: int = 4) -> Dict[str, str]:
    """
    Generate sentences for the given words using Gemini, selecting the best one
    based on the user's FSRS scores.
    """
    if not words:
        return {}

    # Build set of known characters from FSRS data
    all_logs = list(StudyLog.objects.filter(type__in=['read', 'write']).select_related('word'))
    fsrs_cards = fsrs.build_cards_from_logs(all_logs)
    today = datetime.now(timezone.utc)
    
    known_chars = set()
    for (char, type_) in fsrs_cards:
        if type_ == 'read':
            card = fsrs_cards[(char, 'read')]
            ret = fsrs.read_scheduler.get_card_retrievability(card, today)
            if ret > 0.9:
                known_chars.add(char)

    generator = SentenceGenerator(
        known_chars=known_chars,
        target_words=set(words),
        reward_known_char=1.0,
        penalty_unknown_char=-4.0
    )
    
    return generator.generate_vocab_sentences(words)
