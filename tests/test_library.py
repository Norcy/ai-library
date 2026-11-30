import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from library import Client, LibraryError, select_book, select_address, borrow

BOOK={'title':'三体','isbn':'9787536692930','recordId':7}
ITEM={**BOOK,'cartId':9,'status':1}
READER={'readerId':1,'cardNo':'test'}
ADDRESS={'addressId':2,'isDefault':True}

class Tests(unittest.TestCase):
    def test_keyword(self):
        c=Client(); c.request=Mock(return_value={}); c.search('三体')
        c.request.assert_called_once_with('/homePage/book/opac/1/10',query={'detailPage':'true','keyWord':'三体'})
    def test_isbn(self):
        c=Client(); c.request=Mock(); c.search('978-7-5366-9293-0')
        c.request.assert_called_once_with('/homePage/book/opac/1/10',query={'detailPage':'true','isbn':'9787536692930'})
    def test_exact_match(self):
        self.assertEqual(select_book({'data':[BOOK,{**BOOK,'title':'三体解析','recordId':8}]},'三体'),BOOK)
    def test_ambiguous(self):
        with self.assertRaises(LibraryError): select_book({'data':[BOOK,{**BOOK,'recordId':8}]},'三体')
    def test_address(self):
        self.assertEqual(select_address([{'addressId':1},ADDRESS]),ADDRESS)
        with self.assertRaises(LibraryError): select_address([{'addressId':1},{'addressId':3}])
    def test_submit_schema(self):
        c=Client(); c.request=Mock(); c.submit(READER,ADDRESS,ITEM)
        c.request.assert_called_once_with('/mine/order/submit',method='POST',body={'readerId':1,'library':'044006','readerCardNo':'test','addressId':2,'data':[{'cartId':9,'recordId':7,'name':'三体'}]})
    def test_cart_pagination(self):
        c=Client(); c.request=Mock(side_effect=[{'data':[ITEM],'total':2},{'data':[{**ITEM,'cartId':10}],'total':2}]); self.assertEqual(len(c.cart()),2)
    def mock_client(self):
        c=Mock(); c.detail.return_value={'bookInfo':BOOK}; c.search.return_value={'data':[BOOK]}; c.reader.return_value=READER; c.addresses.return_value=[ADDRESS]; c.cart.side_effect=[[],[ITEM]]; c.submit.return_value={'result':'success','successList':[{'name':'三体'}]}; return c
    def test_preview_no_write(self):
        c=self.mock_client(); self.assertFalse(borrow(c,'三体')['submitted']); c.add.assert_not_called(); c.submit.assert_not_called(); c.reader.assert_not_called()
    def test_full_and_no_duplicate(self):
        c=self.mock_client()
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(borrow(c,'三体',7,True,Path(d))['submitted']); c.add.assert_called_once_with(BOOK); c.submit.assert_called_once_with(READER,ADDRESS,ITEM)
            with self.assertRaises(LibraryError): borrow(c,'三体',7,True,Path(d))
            self.assertEqual(c.submit.call_count,1)
    def test_timeout_no_retry(self):
        c=self.mock_client(); c.submit.side_effect=LibraryError('timeout')
        with tempfile.TemporaryDirectory() as d:
            for _ in range(2):
                with self.assertRaises(LibraryError): borrow(c,'三体',7,True,Path(d))
            self.assertEqual(c.submit.call_count,1)
    def test_partial_not_success(self):
        c=self.mock_client(); c.submit.return_value={'result':'partial','successList':[],'failList':[{'message':'无库存'}]}
        with tempfile.TemporaryDirectory() as d: self.assertFalse(borrow(c,'三体',7,True,Path(d))['submitted'])
    def test_unavailable_no_submit(self):
        c=self.mock_client(); c.cart.side_effect=[[{**ITEM,'status':0}]]
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(LibraryError): borrow(c,'三体',7,True,Path(d))
        c.submit.assert_not_called()
    def test_existing_cart_no_add(self):
        c=self.mock_client(); c.cart.side_effect=[[ITEM]]
        with tempfile.TemporaryDirectory() as d: self.assertTrue(borrow(c,'三体',7,True,Path(d))['submitted'])
        c.add.assert_not_called()

if __name__=='__main__': unittest.main()
