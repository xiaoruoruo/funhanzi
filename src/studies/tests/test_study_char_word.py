from datetime import date

from django.test import TestCase
from django.urls import reverse

from studies.models import Book, Lesson, Study, StudyLog, Word, WordEntry


class CharacterStudyGenerationTest(TestCase):
    def test_character_sheet_uses_dictionary_fallback_and_word_pinyin(self):
        book = Book.objects.create(title='Test Book')
        Lesson.objects.create(
            book=book, lesson_num=1, is_learned=True, characters='变,银,行,猫'
        )
        Word.objects.bulk_create([Word(hanzi=char) for char in '变银行猫'])
        WordEntry.objects.bulk_create([
            WordEntry(word='变化', score=0.7),
            WordEntry(word='变动', score=0.6),
            WordEntry(word='银行', score=0.9),
            WordEntry(word='行走', score=1.0),
        ])

        response = self.client.post(reverse('generate_study_chars'), {'num_chars': 4})
        study = Study.objects.get(type='chars')

        self.assertRedirects(response, reverse('view_study', args=[study.pk]))
        self.assertCountEqual(study.content['content'], [
            {'char': '变', 'word': '变化', 'pinyin': 'biàn huà'},
            {'char': '银', 'word': '银行', 'pinyin': 'yín háng'},
            {'char': '行', 'word': '银行', 'pinyin': 'yín háng'},
            {'char': '猫', 'word': '猫', 'pinyin': 'māo'},
        ])

    def test_failed_sheet_uses_dictionary_word_filtered_out_by_review_score(self):
        char = Word.objects.create(hanzi='变')
        StudyLog.objects.create(word=char, type='write', score=1, study_date=date.today())
        WordEntry.objects.create(word='变化', score=1.0)

        response = self.client.post(reverse('generate_failed_study'), follow=True)
        study = Study.objects.get(type='failed')

        self.assertEqual(study.content['content'], [
            {'char': '变', 'word': '变化', 'pinyin': 'biàn huà'},
        ])
        self.assertContains(response, '<td>变化</td>', html=True)
        self.assertContains(response, '<td>biàn huà</td>', html=True)
        self.assertNotContains(response, 'N/A')
