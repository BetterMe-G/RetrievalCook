import unittest
from retrievalcook.reviews import choose_reviews


class ReviewTests(unittest.TestCase):
    def test_selection_filters_noise_deduplicates_and_keeps_concrete_criticism(self):
        praise = {'user_id':'1', 'date':'2018-01-01', 'rating':5,
                  'review':'Easy to cook and tender, with a lovely flavor. I added garlic instead of onion.'}
        criticism = {'user_id':'2', 'date':'2018-01-02', 'rating':2,
                     'review':'The texture was too soft for me, and the result was salty despite following the recipe.'}
        other_praise = {'user_id':'3', 'date':'2018-01-03', 'rating':5,
                        'review':'This was a wonderful dinner for everyone around our family table tonight.'}
        noise = [{'review': value} for value in ['', 'null', 'Excellent!', 'x'*1600]]
        rows = [praise, other_praise, criticism, dict(praise), *noise]
        selected = choose_reviews(rows)
        self.assertEqual(len(selected), 2)
        self.assertEqual({r['user_id'] for r in selected}, {'1','2'})
        self.assertEqual(selected[0]['review'], praise['review'])

    def test_fewer_than_two_reviews_are_not_padded(self):
        self.assertEqual(choose_reviews([]), [])
        row = {'review':'I used fresh tomatoes and cooked this for dinner with my family.', 'rating':4}
        self.assertEqual(len(choose_reviews([row])), 1)
