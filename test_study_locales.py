import re
import unittest
from english_locale import catalog as english
from chinese_locale import catalog as chinese
from experiment_protocol import FINAL_OPTIONS
from questionnaire_spec import SURVEY

def phrases(value):
    if isinstance(value,dict):
        for item in value.values():yield from phrases(item)
    elif isinstance(value,(list,tuple)):
        for item in value:yield from phrases(item)
    elif isinstance(value,str) and re.search('[가-힣]',value):yield value

class StudyLocaleTests(unittest.TestCase):
    def test_current_cards_and_all_questionnaire_copy_have_both_languages(self):
        for language,catalog in [('en',english),('zh',chinese)]:
            strings=catalog()['strings']
            for phrase in set(phrases([FINAL_OPTIONS,SURVEY])):
                with self.subTest(language=language,phrase=phrase):
                    self.assertIn(phrase,strings)
                    self.assertFalse(re.search('[가-힣]',strings[phrase]))

if __name__=='__main__':unittest.main()
