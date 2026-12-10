"""Upcoming ex-dividend dates (RULES.md 13.3): Nasdaq and NSE parsing, amount check vs Yahoo, cell text."""
import datetime as dt
import exdiv as X

def test_parse_nasdaq_and_check():
    rows=[{'symbol':'ADP','dividend_Ex_Date':'12/11/2026','dividend_Rate':1.9,'indicated_Annual_Dividend':7.6,'payment_Date':'1/01/2027'},
          {'symbol':'BRK.B','dividend_Ex_Date':'bad','dividend_Rate':1}]
    p=X.parse_nasdaq(rows)
    assert p=={'ADP':{'ex':'2026-12-11','amount':1.9,'annual':7.6,'pay':'2027-01-01'}}
    assert X.check(p['ADP'],{'rate':7.6,'next_ex':'2026-12-11'},'US')==(True,None)
    assert X.check(dict(p['ADP'],annual=None,amount=20.0),{'rate':7.6},'US')[0] is False           # 20.00 vs 7.60 a year
    assert X.check(p['ADP'],{'rate':7.6,'next_ex':'2026-12-20'},'US')[1]=='Yahoo says 2026-12-20'

def test_parse_nse():
    today=dt.date(2026,12,10)
    items=[{'symbol':'ITC','subject':'Interim Dividend - Rs 6.50 Per Share','exDate':'15-Dec-2026'},
           {'symbol':'ABC','subject':'Interim Dividend - Rs 2 Per Share And Special Dividend - Rs 3 Per Share','exDate':'20-Dec-2026'},
           {'symbol':'OLD','subject':'Final Dividend - Rs 1 Per Share','exDate':'01-Jan-2026'},
           {'symbol':'BB','subject':'Buy Back','exDate':'15-Dec-2026'}]
    p=X.parse_nse(items,today)
    assert set(p)=={'ITC.NS','ABC.NS'} and p['ITC.NS']['amount']==6.5 and p['ABC.NS']['amount']==5.0
    assert X.check(p['ITC.NS'],{'rate':14.0},'IN')[0] is True and X.check(p['ITC.NS'],{'rate':2.0},'IN')[0] is False

def test_cell():
    D={'US':{'items':{'ADP':{'ex':'2026-12-11','amount':1.9,'annual':7.6}}}}
    assert X.cell(D,'ADP',{'rate':7.6},'US')==('2026-12-11 · 1.90',None)
    s,why=X.cell(D,'ADP',{'rate':1.0},'US'); assert s=='2026-12-11 · –⚠' and 'hidden' in why
    assert X.cell(D,'MSFT',{'next_ex':'2026-12-18'},'US')==('2026-12-18',None)   # not in the calendar: Yahoo's date
