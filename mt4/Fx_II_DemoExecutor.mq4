#property strict
#property version "1.020"
input bool EnableDemoExecution=false;
input int PollSeconds=2;
string ROOT="Fx_II\\demo_v040\\";
string secret="",key="";
bool DemoOK(){return IsDemo() && AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO && AccountServer()=="RakutenSecurities-Demo" && AccountCurrency()=="JPY";}
bool Approved(string s){return s=="USDJPY" || s=="MXNJPY" || s=="AUDJPY" || s=="AUDUSD";}
int OnInit(){
 if(!DemoOK() || Symbol()!="USDJPY" || PollSeconds<1)return INIT_FAILED;
 FolderCreate("Fx_II",FILE_COMMON);FolderCreate("Fx_II\\demo_v040",FILE_COMMON);
 int f=FileOpen("Fx_II\\token.txt",FILE_READ|FILE_TXT|FILE_COMMON|FILE_ANSI);
 if(f==INVALID_HANDLE)return INIT_FAILED;
 secret=FileReadString(f);FileClose(f);
 if(StringLen(secret)!=64)return INIT_FAILED;
 key="FXII040_LAST_"+IntegerToString(AccountNumber());
 EventSetTimer(PollSeconds);return INIT_SUCCEEDED;
}
void OnDeinit(const int reason){EventKillTimer();}
bool Armed(){
 int f=FileOpen(ROOT+"arm.txt",FILE_READ|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');if(f==INVALID_HANDLE)return false;
 int a=(int)StringToInteger(FileReadString(f));string s=FileReadString(f);long exp=StringToInteger(FileReadString(f));FileClose(f);
 return a==AccountNumber() && s==AccountServer() && exp>=TimeGMT() && exp-TimeGMT()<=15;
}
void Ack(long id,string action,string code,int ticket){
 int f=FileOpen(ROOT+"ack.csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
 if(f!=INVALID_HANDLE){FileWrite(f,IntegerToString(id),AccountNumber(),AccountServer(),action,code,ticket,(int)TimeGMT());FileClose(f);}
}
void OnTimer(){
 if(!DemoOK())return;
 int f=FileOpen(ROOT+"executor.csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
 if(f!=INVALID_HANDLE){FileWrite(f,AccountNumber(),AccountServer(),(int)TimeGMT(),EnableDemoExecution?"1":"0",IsTradeAllowed()?"1":"0",OrdersTotal(),"1.020",AccountCurrency());FileClose(f);}
 if(!EnableDemoExecution || !IsConnected() || !IsTradeAllowed() || !Armed())return;
 f=FileOpen(ROOT+"command.csv",FILE_READ|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');if(f==INVALID_HANDLE)return;
 long id=StringToInteger(FileReadString(f));string token=FileReadString(f);int a=(int)StringToInteger(FileReadString(f));string server=FileReadString(f),sym=FileReadString(f),action=FileReadString(f),side=FileReadString(f);
 double lots=StringToDouble(FileReadString(f)),sl=StringToDouble(FileReadString(f)),tp=StringToDouble(FileReadString(f));int ticket=(int)StringToInteger(FileReadString(f));
 double loss=StringToDouble(FileReadString(f)),equity=StringToDouble(FileReadString(f)),notional=StringToDouble(FileReadString(f));long expiry=StringToInteger(FileReadString(f));FileClose(f);
 if(id<=0 || token!=secret || a!=AccountNumber() || server!=AccountServer() || !Approved(sym))return;
 if(!GlobalVariableCheck(key))GlobalVariableSet(key,0);
 double previous=GlobalVariableGet(key);
 if(id<=previous || !GlobalVariableSetOnCondition(key,(double)id,previous))return;
 GlobalVariablesFlush();
 if(expiry<TimeGMT() || expiry-TimeGMT()>15 || !Armed()){Ack(id,action,"REJECT_EXPIRY",0);return;}
 if(!SymbolSelect(sym,true) || !DemoOK() || !IsTradeAllowed()){Ack(id,action,"REJECT_DISABLED",0);return;}
 double bid=MarketInfo(sym,MODE_BID),ask=MarketInfo(sym,MODE_ASK),point=MarketInfo(sym,MODE_POINT);
 if(bid<=0 || ask<=bid || point<=0 || TimeCurrent()-MarketInfo(sym,MODE_TIME)>15){Ack(id,action,"REJECT_QUOTE",0);return;}
 if(action=="CLOSE"){
  if(OrdersTotal()!=1 || !OrderSelect(ticket,SELECT_BY_TICKET) || OrderCloseTime()!=0 || OrderMagicNumber()!=260112 || OrderSymbol()!=sym || (OrderType()!=OP_BUY && OrderType()!=OP_SELL)){Ack(id,action,"REJECT_TICKET",0);return;}
  if(!Armed() || !DemoOK())return;
  ResetLastError();bool ok=OrderClose(ticket,OrderLots(),OrderType()==OP_BUY?bid:ask,0,clrGold);
  Ack(id,action,ok?"OK":"UNCERTAIN_"+IntegerToString(GetLastError()),ok?ticket:0);return;
 }
 if(action!="OPEN" || OrdersTotal()!=0 || (side!="BUY" && side!="SELL")){Ack(id,action,"REJECT_ACTION",0);return;}
 if(!MathIsValidNumber(lots)||!MathIsValidNumber(sl)||!MathIsValidNumber(tp)||!MathIsValidNumber(loss)||!MathIsValidNumber(equity)||!MathIsValidNumber(notional)||lots<=0||sl<=0||tp<=0||loss<=0||equity<=0||equity>150000||notional<=0){Ack(id,action,"REJECT_INPUT",0);return;}
 double step=MarketInfo(sym,MODE_LOTSTEP),size=MarketInfo(sym,MODE_LOTSIZE),tick=SymbolInfoDouble(sym,SYMBOL_TRADE_TICK_SIZE),tv=MarketInfo(sym,MODE_TICKVALUE);
 double conversion=sym=="AUDUSD"?MarketInfo("USDJPY",MODE_ASK):1.0;
 if(step<=0 || lots<MarketInfo(sym,MODE_MINLOT)-1e-8 || lots>MarketInfo(sym,MODE_MAXLOT)+1e-8 || MathAbs(lots/step-MathRound(lots/step))>1e-6 || size<=0 || tick<=0 || tv<=0 || conversion<=0 || MathAbs(tv-tick*size*conversion)>tick*size*conversion*.02){Ack(id,action,"REJECT_CONTRACT",0);return;}
 if((ask-bid)/(sym=="AUDUSD"?0.0001:0.01)>2.5){Ack(id,action,"REJECT_SPREAD",0);return;}
 int type=side=="BUY"?OP_BUY:OP_SELL,digits=(int)MarketInfo(sym,MODE_DIGITS);
 double price=type==OP_BUY?ask:bid,dist=(MarketInfo(sym,MODE_STOPLEVEL)+2)*point;
 if((type==OP_BUY && (sl>=bid-dist || tp<=ask+dist)) || (type==OP_SELL && (sl<=ask+dist || tp>=bid-dist))){Ack(id,action,"REJECT_STOPS",0);return;}
 double risk=MathAbs(price-sl)*size*lots*conversion,gross=price*size*lots*conversion;
 if(risk>loss+.01 || risk>equity*(sym=="MXNJPY"?.01:.015) || gross>notional+.01 || gross>equity*(sym=="MXNJPY"?2:3) || MathAbs(tp-price)<1.3*MathAbs(price-sl)){Ack(id,action,"REJECT_RISK",0);return;}
 ResetLastError();double free=AccountFreeMarginCheck(sym,type,lots);
 if(GetLastError()!=0 || free<=0 || AccountFreeMargin()-free>equity*.5 || free<AccountEquity()*.5){Ack(id,action,"REJECT_MARGIN",0);return;}
 if(!Armed() || !DemoOK() || OrdersTotal()!=0){Ack(id,action,"REJECT_FINAL",0);return;}
 ResetLastError();int opened=OrderSend(sym,type,lots,price,0,NormalizeDouble(sl,digits),NormalizeDouble(tp,digits),"FX040#"+IntegerToString(id),260112,0,clrBlue);
 Ack(id,action,opened>0?"OK":"UNCERTAIN_"+IntegerToString(GetLastError()),opened>0?opened:0);
}
