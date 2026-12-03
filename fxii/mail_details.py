"""Bounded Japanese notification templates. No raw exception, URL, AI text,
credentials or account number is exported. Formatting is read-only.
"""
import json,math,re

SYMBOLS=('USDJPY','MXNJPY','AUDJPY','AUDUSD')
LEVEL={'WARN':'警告','WARNING':'警告','ERROR':'エラー','CRITICAL':'重大'}
LABELS={'news':'ニュース取得','feed_health':'価格・観測データ','feed_recovered':'観測復旧',
        'ai_context':'AI判断の整合性','multi_technical':'テクニカル分析','multi_fundamental':'ファンダメンタル分析',
        'demo_execution_halt':'デモ新規発注停止','strategy_research':'仮想戦略研究',
        'loop':'監視処理','analysis':'AI分析','gate':'取引安全判定','bridge':'MT4通信','execution':'注文応答',
        'demo_order_alert':'デモ注文結果'}
EXCEPTIONS={'PermissionError':'ファイルのアクセス権限・共有状態に問題',
    'FileNotFoundError':'必要なファイルが見つからない','TimeoutError':'処理時間超過',
    'APITimeoutError':'AI API応答の時間超過','APIConnectionError':'AI API接続失敗',
    'AuthenticationError':'AI API認証失敗','RateLimitError':'AI API利用制限',
    'BudgetExceeded':'設定されたAPI予算上限に到達する見込み','BadRequestError':'AI API要求が拒否された',
    'InternalServerError':'AI API側のサーバーエラー','ConnectionError':'通信エラー',
    'URLError':'通信・接続エラー','HTTPError':'HTTP通信エラー',
    'ParseError':'取得データの形式を解析できない','JSONDecodeError':'JSON形式不正',
    'UnicodeDecodeError':'文字コードの解析失敗','OperationalError':'DB操作エラー',
    'ValueError':'入力または観測値の検証に失敗','TypeError':'データ型の不整合',
    'KeyError':'必要項目が不足','OSError':'ファイルまたは入出力処理の異常',
    'RuntimeError':'処理実行条件を満たさない','AttributeError':'必要な処理機能または属性が不足'}
REASONS={'Not enough news':'ニュース情報量不足','Fresh pair fundamental required':'最新のファンダメンタル分析が必要',
    'Analysis input exceeds size limit; refusing truncated JSON':'分析入力が上限を超過したため、切り詰めず分析を中止',
    'Fundamental evidence exceeds input limit':'ファンダメンタル分析入力が上限を超過',
    'Incomplete model response':'AI応答が未完了','Incomplete batch response':'一括AI応答が未完了',
    'Monthly API budget would be exceeded':'月額API予算の超過防止',
    'Monthly fundamental budget would be exceeded':'ファンダメンタル分析予算の超過防止',
    'OPENAI_API_KEY not configured':'AI API認証設定が未構成',
    'Primary snapshot unavailable':'基準通貨の観測データ未取得',
    'Primary snapshot stale':'基準通貨の観測データが古い',
    'Stale executor heartbeat':'MT4発注EAの状態情報が古い',
    'Executor mismatch':'MT4発注EAの識別情報不一致',
    'Executor disabled':'MT4発注EAが有効ではない',
    'First execution acknowledged; review before further entries':'前回発注の確認が必要',
    'Account not flat':'口座に保有または未決注文が存在',
    'Balance changed':'口座残高の変化を検出',
    'Arm identity changed':'発注許可時と現在の口座・設定の識別情報が不一致',
    'Executor heartbeat changed during read':'発注EA状態ファイルが読み取り中に変化',
    'Malformed executor heartbeat':'発注EA状態ファイルの形式不正',
    'Primary snapshot stale after heartbeat read':'発注EA状態確認後に基準価格が鮮度上限を超過',
    'Manual swap reference changed before dispatch':'発注直前に手動スワップ参照が変化'}
HOSTS={'www.federalreserve.gov':'米FRB','www.boj.or.jp':'日本銀行','news.google.com':'Googleニュース',
    'www.rba.gov.au':'豪準備銀行','www.bls.gov':'米労働統計局','www.banxico.org.mx':'メキシコ中央銀行',
    'www.abs.gov.au':'豪統計局','www.inegi.org.mx':'メキシコ統計局','en.www.inegi.org.mx':'メキシコ統計局'}
ACK={'REJECT_EXPIRY':'発注許可または指示の有効期限が切れた',
     'REJECT_DISABLED':'取引許可・銘柄選択等の条件を満たさない',
     'REJECT_QUOTE':'価格が未取得または鮮度不足','REJECT_TICKET':'決済対象チケット・保有状態が一致しない',
     'REJECT_ACTION':'注文種別・方向・口座注文数が条件外','REJECT_INPUT':'注文入力値が条件外',
     'REJECT_CONTRACT':'取引単位・数量・換算情報が条件外','REJECT_SPREAD':'スプレッドが上限を超過',
     'REJECT_STOPS':'SL・TPが価格または最小距離条件に不適合',
     'REJECT_RISK':'損失額・取引額・リスクリワードが上限等の条件に不適合',
     'REJECT_MARGIN':'証拠金条件を満たさない','REJECT_FINAL':'発注直前の許可・口座状態確認に失敗',
     'UNCERTAIN_138':'リクオート（提示価格の変更）','UNCERTAIN_128':'取引タイムアウト',
     'UNCERTAIN_130':'ストップ価格条件に関するエラー','UNCERTAIN_134':'証拠金不足に関するエラー',
     'UNCERTAIN_136':'価格提示なし','UNCERTAIN_146':'取引処理中'}
STATE={'BUY':'買い','SELL':'売り','HOLD':'見送り','KEEP':'保有継続','CLOSE':'決済',
       'UNKNOWN':'方向不明','NEUTRAL':'中立','sufficient':'情報十分','insufficient':'情報不足','conflicting':'根拠不一致'}

def symbols(message):
    return list(dict.fromkeys(re.findall(r'\b(?:USDJPY|MXNJPY|AUDJPY|AUDUSD)\b',message)))

def cause(message):
    # Exact known phrases or known exception class at a token boundary.
    # No arbitrary suffix is included in mail.
    for k,v in REASONS.items():
        if k in message:return v
    for k,v in EXCEPTIONS.items():
        if re.search(r'\b'+k+r'\b',message):return v+'（'+k+'）'
    return '詳細原因は未特定（ローカルログに記録）'

def news_details(message):
    out=[]
    for item in message.split(';')[:12]:
        m=re.fullmatch(r'\s*([a-zA-Z0-9.-]+):\s*(HTTP [1-5]\d{2}(?: retry_after=\d{1,8})?|[A-Za-z]+(?:Error|Exception))\s*',item)
        if not m or m[1] not in HOSTS:continue
        v=m[2];http=re.fullmatch(r'HTTP ([1-5]\d{2})(?: retry_after=(\d{1,8}))?',v)
        if http:
            code=int(http[1]);why={403:'アクセス拒否',404:'配信先が見つからない',429:'アクセス頻度制限'}.get(code,'配信元サーバーエラー' if code>=500 else 'HTTPエラー')
            detail=why+'（HTTP '+str(code)+'）'
            if http[2]:detail+=' / 再取得待機 '+str(int(http[2]))+'秒'
        else:detail=cause(v)
        out.append('・'+HOSTS[m[1]]+'：'+detail)
    return list(dict.fromkeys(out))[:6]

def warning(level,kind,message,block_reason=None):
    sy=symbols(message);target='、'.join(sy) if sy else '共通処理（個別通貨未特定）'
    title=LABELS.get(kind,'その他の監視イベント')
    lines=['重要度：'+LEVEL.get(level,'警告'),'対象：'+title+' / '+target]
    if kind=='news':
        info=news_details(message)
        lines+=['状況：一部または全部のニュース取得に失敗。']+(info or ['取得元・原因の詳細は未特定。'])
        lines+=['影響：情報が不足・古くなる可能性があります。全配信元停止を意味しません。',
                '確認：AI品質評価の情報源別取得状態・次回更新を確認。']
    elif kind=='feed_health':
        lines+=['状況：価格または観測データが利用できない状態を検知（180秒以上の継続判定）。',
                '影響：対象通貨の最新情報に基づく判断ができない可能性。通信切断と断定はできません。',
                '確認：MT4稼働・対象チャート・観測EA・価格の鮮度を確認。']
    elif kind=='ai_context':
        lines+=['状況：AIの相場方向と売買判断または根拠の整合性を検証し、見送りへ補正。']
        for m in list(re.finditer(r'(?:(USDJPY|MXNJPY|AUDJPY|AUDUSD) )?(BUY|SELL|HOLD|KEEP|CLOSE)/(BUY|SELL|NEUTRAL|UNKNOWN)/(sufficient|insufficient|conflicting) -> HOLD/UNKNOWN/(insufficient|conflicting)',message))[:4]:
            lines.append('・'+((m[1]+'：') if m[1] else '')+STATE[m[2]]+' / '+STATE[m[3]]+' / '+STATE[m[4]]+' → 見送り / 方向不明 / '+STATE[m[5]])
        lines+=['影響：当該AI判断から新規売買を採用しません。','確認：AI品質評価で判断方向・根拠・リスクを確認。']
    elif kind=='demo_execution_halt':
        lines+=['状況：新規デモ発注許可を解除。','原因：'+(REASONS[block_reason] if isinstance(block_reason,str) and block_reason in REASONS else cause(message)),
                '影響：新規発注停止。既存ポジションを決済したという通知ではありません。',
                '確認：MT4の取引・口座履歴、未解決注文、発注停止理由を確認。自動再開しません。']
    elif kind in ('multi_technical','multi_fundamental','analysis'):
        lines+=['状況：AI分析処理が正常完了しませんでした。','原因：'+cause(message),
                '影響：対象分析が更新されない可能性。新規注文の成立を示す通知ではありません。',
                '確認：AI品質評価の情報鮮度・API予算・分析エラーを確認。']
    elif kind=='strategy_research':
        lines+=['状況：仮想戦略の評価処理で異常。','原因：'+cause(message),
                '影響：研究の評価・仮想決済記録に欠損が生じる可能性。',
                '確認：研究画面の更新日時・ジャーナルを確認。MT4注文成立を示す通知ではありません。']
    else:
        lines+=['状況：監視・安全判定処理で異常を検知。','原因：'+cause(message),
                '影響：詳細な処理結果は未確認。注文成立・全停止とは断定できません。',
                '確認：対象機能の最新状態とジャーナルを確認。']
    return '\n'.join(lines)

def recovery(message):
    sy=symbols(message)
    return '対象：'+('、'.join(sy) if sy else '観測処理')+'\n状況：観測データの利用可能状態への復帰を検知。\n確認：価格鮮度と接続状態を確認。デモ発注再開・注文成立を意味しません。'

def numeric(v,d=2):
    if type(v) not in (int,float) or not math.isfinite(v):return '未取得'
    return f'{v:,.{d}f}'

def order_alert(db,message):
    m=re.fullmatch(r'(USDJPY|MXNJPY|AUDJPY|AUDUSD) order #([1-9]\d{0,11}): (rejected|unknown)(?: \(([A-Z0-9_]{1,40})\))?',message)
    if not m:return '状況：デモ注文の異常通知。\n注文結果の詳細は未特定。MT4取引・口座履歴とFx_II未解決注文を確認してください。'
    sym,ident,state,code=m.groups();r=db.execute('SELECT symbol,action,status,detail,payload,ticket FROM demo_transport WHERE id=? AND symbol=?',(int(ident),sym)).fetchone()
    lines=['対象：'+sym,'注文管理ID：#'+ident,'結果：'+('拒否（当該注文は成立せず）' if state=='rejected' else '不明（約定の有無を確認できず）')]
    if r and r['action'] in ('OPEN','CLOSE'):
        lines.append('注文種別：'+('新規' if r['action']=='OPEN' else '決済'))
        try:p=json.loads(r['payload'])
        except (ValueError,TypeError):p={}
        if isinstance(p,dict):
            if p.get('side') in ('BUY','SELL'):lines.append('方向：'+STATE[p['side']])
            if type(p.get('lots')) in (int,float) and math.isfinite(p['lots']) and p['lots']>0:lines.append('要求数量：'+numeric(p['lots'])+' Lot')
            d=5 if sym=='AUDUSD' else 3
            for k,label in (('sl','要求SL'),('tp','要求TP')):
                if type(p.get(k)) in (int,float) and math.isfinite(p[k]) and p[k]>0:lines.append(label+'：'+numeric(p[k],d))
            if type(p.get('ticket')) is int and p['ticket']>0:lines.append('対象チケット：#'+str(p['ticket']))
    if code and (code in ACK or re.fullmatch(r'UNCERTAIN_\d{1,5}',code)):
        lines.append('原因：'+ACK.get(code,'MT4応答エラー（詳細未特定）')+' / '+code)
    else:lines.append('原因：注文応答を確認できないか、詳細原因未特定。')
    if state=='unknown':lines+=['影響：新規発注許可解除・未解決注文の照合が必要。','確認：MT4取引タブ・口座履歴で約定有無を確認。自動再送なし。']
    else:lines+=['影響：当該要求の拒否。既存建玉の状態は別途確認が必要。','確認：MT4取引・注文条件・Fx_II停止理由を確認。自動再送なし。']
    return '\n'.join(lines)

def position_details(symbol,previous,current,positions,trades):
    d=5 if symbol=='AUDUSD' else 3
    live={str(p['ticket']):p for p in positions}
    closed={str(t['ticket']):t for t in (trades or [])}
    def describe(v):
        return STATE.get(v[0],'不明')+' / '+numeric(v[1])+' Lot / SL '+numeric(v[2],d)+' / TP '+numeric(v[3],d)
    out=['対象：'+symbol+'（楽天デモ・MT4観測）']
    for t in sorted(current.keys()-previous.keys()):
        p=live.get(t,{})
        out+=['新規保有確認 #'+t,describe(current[t]),'建値：'+numeric(p.get('price'),d)]
    for t in sorted(previous.keys()-current.keys()):
        p=closed.get(t,{})
        out+=['決済履歴確認 #'+t,describe(previous[t]),'建値：'+numeric(p.get('open_price'),d)+' / 決済値：'+numeric(p.get('close_price'),d),
              '純損益：'+numeric(p.get('net'))+' 円（為替差損益 '+numeric(p.get('pnl'))+' / 注文Swap '+numeric(p.get('swap'))+' / 手数料 '+numeric(p.get('commission'))+' 円）',
              '決済理由・残高調整の帰属は未照合。']
    for t in sorted(current.keys()&previous.keys()):
        if current[t]!=previous[t]:out+=['保有内容変更 #'+t,'変更前：'+describe(previous[t]),'変更後：'+describe(current[t])]
    out.append('確認：MT4取引・口座履歴と照合してください。')
    return '\n'.join(out)
