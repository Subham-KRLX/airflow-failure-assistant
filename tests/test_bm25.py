import unittest

from scripts.bm25 import BM25, tokenize


class TokenizeTests(unittest.TestCase):
    def test_keeps_code_names_whole_and_lowercase(self):
        self.assertEqual(tokenize('KubernetesPodOperator fails: wait_for_completion=False'),
                         ['kubernetespodoperator', 'fails', 'wait_for_completion', 'false'])


class BM25Tests(unittest.TestCase):
    def setUp(self):
        self.index = BM25({
            1: 'scheduler crashes with a deadlock in mysql',
            2: 'ui button is disabled',
            3: 'mysql hook ignores ssl params',
        })

    def test_ranks_the_closest_document_first(self):
        self.assertEqual(self.index.search('mysql deadlock in scheduler')[0], 1)

    def test_leaves_out_documents_without_a_shared_word(self):
        self.assertNotIn(2, self.index.search('mysql deadlock'))

    def test_rare_words_count_more_than_common_ones(self):
        index = BM25({1: 'error ssl', 2: 'error', 3: 'error'})
        self.assertGreater(index.idf('ssl'), index.idf('error'))

    def test_finds_nothing_for_unknown_words(self):
        self.assertEqual(self.index.search('kafka'), [])


if __name__ == '__main__':
    unittest.main()
