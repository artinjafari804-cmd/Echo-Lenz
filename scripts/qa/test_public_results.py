import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server

def match(title,image,thumbnail='https://example.com/thumb.jpg'):
    return {'title':title,'image':{'link':image},'thumbnail':thumbnail,'link':'https://example.com/'+title,'source':title}

class PublicResultsTests(unittest.TestCase):
    def test_shared_thumbnail_does_not_replace_original_metadata(self):
        rows=server.public_result_rows([match('one','https://example.com/1.jpg'),match('two','https://example.com/2.jpg')],6)
        self.assertEqual([row['title'] for row in rows],['one','two'])
        self.assertEqual(rows[1]['source_page'],'https://example.com/two')

    def test_tracking_duplicates_do_not_consume_result_slots(self):
        rows=server.public_result_rows([match('one','https://example.com/1.jpg?utm_source=a'),match('duplicate','https://example.com/1.jpg?utm_source=b'),match('two','https://example.com/2.jpg')],2)
        self.assertEqual([row['title'] for row in rows],['one','two'])
        self.assertIn('utm_source=a',rows[0]['media_url'],'Fetched URLs must not be rewritten')

    def test_real_query_variants_and_signed_urls_stay_distinct(self):
        rows=server.public_result_rows([match('one','https://example.com/image?id=1&signature=a'),match('two','https://example.com/image?id=2&signature=b')],6)
        self.assertEqual(len(rows),2)

if __name__=='__main__':unittest.main()
