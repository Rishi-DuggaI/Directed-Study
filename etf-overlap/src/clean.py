import re, pandas as pd, numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT/'data'/'clean_tech_etf_holdings.csv'
NON_EQUITY = re.compile(r"repurchase|money market|treasury|t-bill|\bbill\b|government obli|govt|dreyfus|agpxx|\bcash\b|\betf\b|\bfunds?\b|spdr|select sector|state street global|\bportfolio|citigroup global|\blex\b|%|\d\d/\d\d/\d\d|trust etf|ethereum|bitcoin|chainlink|solana", re.I)
SUFFIX = re.compile(r"\b(INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|NV|N V|SA|AG|SE|LLC|LP|THE|HOLDINGS?|GROUP|CL(ASS)? [A-C]|SP ADR|ADR|SPONSORED|REG|ORD|SHS|COM)\b")
ALIAS = {  # truncated / variant spellings -> canonical key
 'TAIWAN SEMICONDUCTOR':'TAIWAN SEMICONDUCTOR','TSMC':'TAIWAN SEMICONDUCTOR','ALPHABET':'ALPHABET',
 'META PLATFORMS':'META PLATFORMS','BERKSHIRE':'BERKSHIRE HATHAWAY','SAMSUNG ELECTRONICS':'SAMSUNG ELECTRONICS',
 'ASML':'ASML','ARM':'ARM','SK HYNIX':'SK HYNIX','ADVANCED MICRO':'ADVANCED MICRO DEVICES','TEXAS INSTRUMENT':'TEXAS INSTRUMENTS',
 'INTERNATIONAL BUSINESS':'IBM','IBM':'IBM','APPLIED MATERIAL':'APPLIED MATERIALS','SALESFORCE':'SALESFORCE','AMAZON':'AMAZON'}
TICKER = {'NVIDIA':'NVDA','APPLE':'AAPL','MICROSOFT':'MSFT','BROADCOM':'AVGO','ALPHABET':'GOOGL','META PLATFORMS':'META','AMAZON':'AMZN',
 'TAIWAN SEMICONDUCTOR':'TSM','ADVANCED MICRO DEVICES':'AMD','MICRON TECHNOLOGY':'MU','ORACLE':'ORCL','SALESFORCE':'CRM','INTEL':'INTC',
 'IBM':'IBM','CISCO SYSTEMS':'CSCO','QUALCOMM':'QCOM','TEXAS INSTRUMENTS':'TXN','APPLIED MATERIALS':'AMAT','LAM RESEARCH':'LRCX','KLA':'KLAC',
 'MARVELL TECHNOLOGY':'MRVL','ANALOG DEVICES':'ADI','ARISTA NETWORKS':'ANET','PALANTIR TECHNOLOGIES':'PLTR','INTUIT':'INTU','ADOBE':'ADBE',
 'SERVICENOW':'NOW','SYNOPSYS':'SNPS','CADENCE DESIGN SYSTEMS':'CDNS','CROWDSTRIKE':'CRWD','DATADOG':'DDOG','PALO ALTO NETWORKS':'PANW',
 'TESLA':'TSLA','NETFLIX':'NFLX','SHOPIFY':'SHOP','ASML':'ASML','ARM':'ARM','SK HYNIX':'SK Hynix','SAMSUNG ELECTRONICS':'Samsung',
 'FORTINET':'FTNT','WORKDAY':'WDAY','SNOWFLAKE':'SNOW','CLOUDFLARE':'NET','ZSCALER':'ZS','MONOLITHIC POWER SYSTEMS':'MPWR','NXP SEMICONDUCTORS':'NXPI',
 'MICROCHIP TECHNOLOGY':'MCHP','ON SEMICONDUCTOR':'ON','SEAGATE TECHNOLOGY':'STX','WESTERN DIGITAL':'WDC','DELL TECHNOLOGIES':'DELL',
 'HEWLETT PACKARD ENTERPRISE':'HPE','GILEAD SCIENCES':'GILD','AMGEN':'AMGN','ABBVIE':'ABBV','VERTEX PHARMACEUTICALS':'VRTX',
 'REGENERON PHARMACEUTICALS':'REGN','ALNYLAM PHARMACEUTICALS':'ALNY','JOHNSON JOHNSON':'JNJ','AUTODESK':'ADSK','APPLOVIN':'APP',
 'ROPER TECHNOLOGIES':'ROP','CORNING':'GLW','AMPHENOL':'APH','MOTOROLA SOLUTIONS':'MSI','TE CONNECTIVITY':'TEL','SANDISK':'SNDK',
 'FAIR ISAAC':'FICO','GARTNER':'IT','ACCENTURE':'ACN','UBER TECHNOLOGIES':'UBER','DOORDASH':'DASH','ASTERA LABS':'ALAB','COHERENT':'COHR',
 'CIENA':'CIEN','LUMENTUM':'LITE','TERADYNE':'TER','SUPER MICRO COMPUTER':'SMCI','VERTIV':'VRT','ENTEGRIS':'ENTG','QORVO':'QRVO','SKYWORKS SOLUTIONS':'SWKS'}

def norm(s):
    s = str(s).upper().replace('&',' ')
    s = re.sub(r"[^A-Z0-9 ]"," ",s); s = SUFFIX.sub(" ",s); s = re.sub(r"\s+"," ",s).strip()
    for k,v in ALIAS.items():
        if s.startswith(k): return v
    return s

def load():
    raw = pd.read_csv(SRC, dtype={'stock_cusip':str,'etf_id':str})
    df = raw.dropna(subset=['stock_name']).copy()
    df['etf'] = df.etf_id.fillna('NOID:'+df.etf_name)
    df = df[~df.stock_name.str.contains(NON_EQUITY)]
    df['asset'] = df.stock_name.map(norm)
    df = df[df.asset!='']
    # stacked snapshots: keep first row per (fund, security); share classes merged into one asset
    df['sec'] = df.stock_cusip.where(df.stock_cusip!='000000000', 'N:'+df.asset)
    df = df.drop_duplicates(['etf','sec'])
    df = df.groupby(['etf','etf_name','asset'],as_index=False).portfolio_weight_pct.sum()
    df['label'] = df.asset.map(lambda a: TICKER.get(a, a.title()[:22]))
    return raw, df

if __name__=='__main__':
    raw, df = load()
    print(len(raw),'->',len(df),'rows;',df.etf.nunique(),'funds;',df.asset.nunique(),'assets')
    c = df.groupby('asset').etf.nunique().sort_values(ascending=False)
    print(c.head(45).to_string())
    w=df.groupby('etf').portfolio_weight_pct.sum(); print(w.describe())
