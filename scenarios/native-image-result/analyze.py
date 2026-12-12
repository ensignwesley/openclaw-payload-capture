"""Exact on-wire JSON spans, never a reserialization for byte/hash evidence."""
import base64,hashlib,json,re
sha=lambda x:hashlib.sha256(x).hexdigest()
DEC=json.JSONDecoder()
def skip(s,p):
    while p<len(s) and s[p].isspace():p+=1
    return p
def spans(raw):
    s=raw.decode('utf-8');p=skip(s,0);assert s[p]=='{';p+=1
    found={}
    while True:
        p=skip(s,p)
        if s[p]=='}':break
        k,e=DEC.raw_decode(s,p);p=skip(s,e);assert s[p]==':';p=skip(s,p+1);v,e=DEC.raw_decode(s,p)
        found[k]=(p,e,v);p=skip(s,e)
        if s[p]==',':p+=1
    a,b,m=found['messages'];assert isinstance(m,list) and m
    q=skip(s,a+1);_,e=DEC.raw_decode(s,q)
    return s[a:b].encode(),s[q:e].encode(),m

def measure(raw):
    array,first,m=spans(raw);images=[];markers=[]
    for mi,msg in enumerate(m):
        for marker in re.findall(r'ROW3_(?:IMAGE|PLAIN)_\d{2}',json.dumps(msg,ensure_ascii=False)):
            if marker not in markers:markers.append(marker)
        def visit(value,path):
            if isinstance(value,dict):
                if value.get('type')=='image' and value.get('source',{}).get('type')=='base64':
                    src=value['source'];data=base64.b64decode(src['data'],validate=True)
                    images.append({'messageIndex':mi,'path':path,'bytes':len(data),'base64Bytes':len(src['data']),'sha256':sha(data),'mimeType':src.get('media_type')})
                for k,v in value.items():visit(v,path+'/'+str(k))
            elif isinstance(value,list):
                for k,v in enumerate(value):visit(v,path+'/'+str(k))
        visit(msg,'messages/'+str(mi))
    return {'requestBytes':len(raw),'requestSha256':sha(raw),'messagesBytes':len(array),'messagesSha256':sha(array),'firstMessageBytes':len(first),'firstMessageSha256':sha(first),'messageCount':len(m),'sourceTurnMarkers':markers,'oldestSourceTurn':markers[0] if markers else None,'images':images,'decodedImageBytes':sum(i['bytes'] for i in images),'encodedImageBytes':sum(i['base64Bytes'] for i in images)}

def consecutive(previous,current,left,right):
    a,b=previous,current
    return {'left':left,'right':right,'firstMessageChanged':a['firstMessageSha256']!=b['firstMessageSha256'],'messageCountDelta':b['messageCount']-a['messageCount'],'messagesByteDelta':b['messagesBytes']-a['messagesBytes'],'oldestSourceTurnChanged':a['oldestSourceTurn']!=b['oldestSourceTurn'],'lostSourceTurns':[t for t in a['sourceTurnMarkers'] if t not in b['sourceTurnMarkers']],'lostSourceImages':[x['sha256'] for x in a['images'] if x['sha256'] not in {y['sha256'] for y in b['images']}],'rawDiff':{'left':left,'right':right,'normalization':'none; complete original bytes retained, compare exact spans','leftRequestBytes':a['requestBytes'],'rightRequestBytes':b['requestBytes']}}

def threshold_status(storage,reader_bound=None):
    before_plain=[s for s in storage if s['turn']<=15]
    bound=reader_bound or {}
    known=bound.get('verified') is True and all(isinstance(bound.get(k),int) and bound[k]>0 for k in ('maxBytes','maxEvents'))
    byte_crossed=any(s['transcriptBytes']>bound['maxBytes'] for s in before_plain) if known else None
    event_crossed=any(s.get('eventCount',0)>bound['maxEvents'] for s in before_plain) if known else None
    return {'nominalDecimal10MBCrossedBeforePlaintext':any(s['transcriptBytes']>10000000 for s in before_plain),'nominalBinary10MiBCrossedBeforePlaintext':any(s['transcriptBytes']>10485760 for s in before_plain),'actualReaderBoundKnown':known,'actualReaderMaxBytes':bound.get('maxBytes') if known else None,'actualReaderMaxEvents':bound.get('maxEvents') if known else None,'actualReaderByteBoundExercisedBeforePlaintext':byte_crossed,'actualReaderEventBoundExercisedBeforePlaintext':event_crossed,'actualReaderBoundExercisedBeforePlaintext':bool(byte_crossed or event_crossed) if known else None}

def classify(rows,receipts,storage,compaction,reader_bound=None):
    thresholds=threshold_status(storage,reader_bound)
    full=len(rows)==17 and len(receipts)==17 and all(r['wait'].get('status')=='ok' for r in receipts)
    imageok=all(len(rows[i]['images'])>=i+1 for i in range(min(15,len(rows))))
    drift=any(b['firstMessageSha256']!=a['firstMessageSha256'] or b['messageCount']<a['messageCount'] for a,b in zip(rows,rows[1:]))
    if not full or not imageok:return 'SETUP_UNQUALIFIED'
    if not compaction.get('qualifiedAbsent'):return 'COMPACTION_OBSERVED_OR_UNRESOLVED'
    if thresholds['actualReaderBoundExercisedBeforePlaintext']:
        return 'POSITIVE_PREFIX_DRIFT' if drift else 'NEGATIVE_NO_PREFIX_DRIFT'
    if not thresholds['nominalBinary10MiBCrossedBeforePlaintext'] or not thresholds['nominalDecimal10MBCrossedBeforePlaintext']:return 'THRESHOLD_UNEXERCISED'
    if not thresholds['actualReaderBoundKnown']:
        return 'PREFIX_DRIFT_AT_OBSERVED_VOLUME/READER_BOUND_UNVERIFIED' if drift else 'NO_LOSS_AT_OBSERVED_VOLUME/READER_BOUND_UNVERIFIED'
    return 'READER_BOUND_UNEXERCISED'

def exact_diff(left,right,leftref,rightref):
 """Lossless full raw byte edit; replacement bytes referenced, not duplicated."""
 limit=min(len(left),len(right));prefix=0;chunk=65536
 while prefix+chunk<=limit and left[prefix:prefix+chunk]==right[prefix:prefix+chunk]:prefix+=chunk
 while prefix<limit and left[prefix]==right[prefix]:prefix+=1
 suffix=0;remaining=limit-prefix
 while suffix+chunk<=remaining and left[len(left)-suffix-chunk:len(left)-suffix]==right[len(right)-suffix-chunk:len(right)-suffix]:suffix+=chunk
 while suffix<remaining and left[len(left)-suffix-1]==right[len(right)-suffix-1]:suffix+=1
 leftend=len(left)-suffix;rightend=len(right)-suffix
 # This assertion exercises the complete edit script without normalization.
 assert left[:prefix]+right[prefix:rightend]+left[leftend:]==right
 return {'format':'lossless-single-replacement-referenced-byte-diff-v1','left':leftref,'right':rightref,'leftSha256':sha(left),'rightSha256':sha(right),'commonPrefixBytes':prefix,'commonSuffixBytes':suffix,'deleteFromLeft':{'offset':prefix,'bytes':leftend-prefix},'insertFromRight':{'offset':prefix,'bytes':rightend-prefix},'leftBytes':len(left),'rightBytes':len(right),'reconstructionVerified':True,'normalization':'none'}
