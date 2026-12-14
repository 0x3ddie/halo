import json
import random
import unittest
from json_protocol import complete, viable, token_bytes
from backend import Pick

class JSONTests(unittest.TestCase):
    def test_all_prefixes(self):
        objs=[{},{"unknown key":{"unrestricted":[None, True, -1.234e-32,{}, "æ\r\n💖", '\"\\']}}, {"type":"inspect","group":"troop","id":"stranger"}, {"a":"\ud800"}]
        for obj in objs:
            for ascii in [False, True]:
                try: text=json.dumps(obj,ensure_ascii=ascii).encode()
                except UnicodeEncodeError: continue
                self.assertTrue(complete(text),text)
                for n in range(len(text)+1):
                    self.assertTrue(viable(text[:n]),text[:n])
    def test_bad_json(self):
        for value in [b'[2]',b'{} prose',b'{"a":01}',b'{"a": }',b'Null',b'{"a":1,}',b'{"a":Infinity}',b'{"a":"\xff"}',b'{"a":"\xf0\x80\x80\x80"}']:
            self.assertFalse(viable(value),value)
    def test_lexical_prefix(self):
        self.assertTrue(viable(b'{"a": 9.'))
        self.assertTrue(viable(b'{"a": -1.23e-'))
        self.assertTrue(viable(b'   '))
        self.assertFalse(complete(b'   '))
    def test_duplicates_allowed_by_surface_grammar(self):
        self.assertTrue(complete(b'{"a":2,"a":3}')) # canonical evaluator rejects
    def test_channel_conditioning(self):
        s=object.__new__(Pick); s.vocab={2:b'{}',3:b'plain',4:b' '}; s.ids=(10,11,12,13,14);s.states=['think'];s.values=[b'']
        self.assertEqual(s.next(0,3),'think')
        self.assertEqual(s.next(0,13),'role')
        s.states=['json']
        self.assertIsNone(s.next(0,13))
        self.assertEqual(s.next(0,2),'json')
        self.assertIsNone(s.next(0,3))
        s.values=[b'{}']
        self.assertEqual(s.next(0,13),'end')
        self.assertIsNone(s.next(0,2))
    def test_bytes(self):
        self.assertEqual(token_bytes({'Ġÿ':14}),{14:b' \xff'})

if __name__=='__main__': unittest.main()
