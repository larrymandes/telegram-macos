"""Pure, offline independent projection. No runner, no network, no input capabilities."""
import re, uuid
ROUTES={'away':('away_message','business.message','message',101,3,'QA SAVED AWAY — exact ID wins despite earlier aliases'), 'greetings':('greeting_message','business.message','message',201,2,'QA SAVED GREETING — exact ID wins despite earlier aliases'),'quickreplies':('quick_replies','business.quickreplies','qa_quote',301,2,'QA ORDINARY QUOTE')}
PHASES=('hub','parent','editor','returned')
def require(c,why):
    if not c: raise ValueError(why)
def marker(allrows,row,phase,route,pid,width,theme):
    perk,parent,control,sid,n,base=ROUTES[route]; i=PHASES.index(phase)
    require(i==len(allrows),'order'); require((row.get('phase'),row.get('route'),row.get('pid'),row.get('width'),row.get('theme'))==(phase,route,pid,width,theme),'identity')
    require(type(row.get('selectedId')) is int and row['selectedId']==sid and type(row.get('count')) is int and row['count']==n,'seed')
    require(row.get('screen')==('premium.boarding',parent,'chat.screen',parent)[i],'screen'); require(row.get('target') in ({perk},{control},{'bar.back','glass.back'},{control})[i],'target')
    require(isinstance(row.get('page'),str) and len(row['page'])>0 and isinstance(row.get('window'),str) and len(row['window'])>0,'page/window')
    require(isinstance(row.get('nonce'),str) and uuid.UUID(row['nonce']).version==4 and all(r['nonce']!=row['nonce'] for r in allrows),'nonce')
    require(isinstance(row.get('path'),str) and bool(row['path']), 'path'); pt=row.get('windowPoint');require(type(pt)is list and len(pt)==2 and all(type(x)is int for x in pt) and 0<=pt[0]<width and 0<=pt[1]<800, 'visible')
    require(all(r['window']==row['window'] for r in allrows),'new window');require((i==3 and row['page']==allrows[1]['page']) or (i<3 and all(r['page']!=row['page'] for r in allrows)), 'stack return/replacement')
    if i==0: require(row.get('source')=='business_standalone' and row.get('period')==1, 'hub source/period')
    ids=[sid*100+j for j in range(1,n+1)] if i==2 else []; texts=[base+' #'+str(j) for j in range(1,n+1)] if i==2 else []
    require(row.get('editorIds')==ids and row.get('editorTexts')==texts,'wrong editor rows')
    if i in (1,3):
        texts=row.get('rowTexts');require(isinstance(texts,list) and ((('/qa_quote ' if route=='quickreplies' else '')+base+' #1') in texts) and (('+%s MORE'%(n-1) if route=='quickreplies' else str(n)) in texts), 'visible parent preview/count')
    if i==3: require(row.get('sameParentAndState') is True and row.get('unchangedSettingsAndList') is True,'return state')
