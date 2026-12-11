//+------------------------------------------------------------------+
//| Fx_II_Bridge.mq4  USDJPY DEMO ONLY  /  Windows MT4                |
//| Executes at most once per persisted command id.                  |
//+------------------------------------------------------------------+
#property strict
#property version "1.050"
#property description "Fx_II demo-only file bridge. Attach to USDJPY on Rakuten MT4 demo."

input int MagicNumber = 260112;
input int PollSeconds = 5;
input int SlippagePoints = 20;
input double AbsoluteMaxRiskPercent = 5.0;
input double AbsoluteMaxSpreadPips = 3.0;

string ROOT="Fx_II\\";
string gvar="";
string secret="";
datetime lastBars=0;
uint lastQuoteTick=0;
bool quoteSeen=false;

// MT4 TimeCurrent() stops advancing when quotes stop. Track real elapsed
// time since a USDJPY tick independently of the broker/server clock.
int QuoteAgeSeconds()
{
   if(!quoteSeen || !IsConnected())return(2147483647);
   uint elapsed=GetTickCount()-lastQuoteTick;
   return((int)(elapsed/1000));
}

int OnInit()
{
   if(Symbol()!="USDJPY" || !IsDemo() || (int)AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO)
   {
      Print("Fx_II REFUSED: attach only to USDJPY on a demo account");
      return(INIT_FAILED);
   }
   if(MagicNumber!=260112 || AbsoluteMaxRiskPercent>5.0 || AbsoluteMaxRiskPercent<=0.0 || AbsoluteMaxSpreadPips>3.0)
   {
      Print("Fx_II REFUSED: security parameters must not exceed demo safety caps");
      return(INIT_FAILED);
   }
   int fh=FileOpen(ROOT+"token.txt",FILE_READ|FILE_TXT|FILE_COMMON|FILE_ANSI);
   if(fh==INVALID_HANDLE){Print("Fx_II: token.txt missing. Run setup.ps1 before attaching EA.");return(INIT_FAILED);}
   secret=FileReadString(fh);FileClose(fh);
   if(StringLen(secret)!=64){Print("Fx_II: invalid bridge secret");return(INIT_FAILED);}
   gvar="FXII_"+IntegerToString(AccountNumber())+"_"+IntegerToString(MagicNumber)+"_LAST";
   EventSetTimer(MathMax(1,PollSeconds));
   Print("Fx_II bridge initialized. Demo only / USDJPY / account ",AccountNumber());
   WriteState(); WritePositions(); WriteHistory(); WriteAdjustments(); ExportBars();
   return(INIT_SUCCEEDED);
}
void OnDeinit(const int reason){EventKillTimer();}
void OnTick(){lastQuoteTick=GetTickCount();quoteSeen=true;} // I/O is timer-driven.
void OnTimer()
{
   if(!IsDemo() || Symbol()!="USDJPY")return;
   WriteState();WritePositions();WriteMarginEvidence();
   if(TimeLocal()-lastBars>=60){ExportBars();WriteHistory();WriteAdjustments();lastBars=TimeLocal();}
   // v0.4.0 observation/paper phase: legacy command reader disabled.
}
void WriteState()
{
   RefreshRates();
   int f=FileOpen(ROOT+"state.csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
   if(f==INVALID_HANDLE)return;
   FileWrite(f,
      IntegerToString((int)TimeCurrent()), IntegerToString(AccountNumber()), "1", AccountServer(),Symbol(),
      IntegerToString(Digits), DoubleToString(Point,8), DoubleToString(Bid,Digits),DoubleToString(Ask,Digits),
      DoubleToString(MarketInfo(Symbol(),MODE_TICKVALUE),8),DoubleToString(MarketInfo(Symbol(),MODE_TICKSIZE),6),
      DoubleToString(MarketInfo(Symbol(),MODE_LOTSTEP),5),DoubleToString(MarketInfo(Symbol(),MODE_MINLOT),5),
      DoubleToString(MarketInfo(Symbol(),MODE_MAXLOT),5),DoubleToString(MarketInfo(Symbol(),MODE_STOPLEVEL),2),
      DoubleToString(MarketInfo(Symbol(),MODE_SWAPLONG),5),DoubleToString(MarketInfo(Symbol(),MODE_SWAPSHORT),5),
      IntegerToString((int)MarketInfo(Symbol(),MODE_SWAPTYPE)), DoubleToString(AccountBalance(),2),
      DoubleToString(AccountEquity(),2),DoubleToString(AccountFreeMargin(),2),IsTradeAllowed()?"1":"0",
      IntegerToString(QuoteAgeSeconds()),IntegerToString(MagicNumber),AccountCurrency(),
      DoubleToString(MarketInfo(Symbol(),MODE_LOTSIZE),2),
      DoubleToString(SymbolInfoDouble(Symbol(),SYMBOL_TRADE_TICK_SIZE),8),
      SymbolInfoString(Symbol(),SYMBOL_CURRENCY_MARGIN));
   FileClose(f);
   if(QuoteAgeSeconds()<=120)
   {
      int clock=FileOpen(ROOT+"clock.csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
      if(clock!=INVALID_HANDLE)
      {
         FileWrite(clock,AccountNumber(),(int)TimeCurrent(),(int)TimeGMT());
         FileClose(clock);
      }
   }
}
void WritePositions()
{
   int f=FileOpen(ROOT+"positions.csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
   if(f==INVALID_HANDLE)return;
   for(int i=OrdersTotal()-1;i>=0;i--)
   {
      if(!OrderSelect(i,SELECT_BY_POS,MODE_TRADES))continue;
      if(OrderMagicNumber()!=MagicNumber || OrderSymbol()!=Symbol())continue;
      if(OrderType()!=OP_BUY && OrderType()!=OP_SELL)continue;
      FileWrite(f,IntegerToString(OrderTicket()),OrderType()==OP_BUY?"BUY":"SELL",
         DoubleToString(OrderLots(),5),DoubleToString(OrderOpenPrice(),Digits),
         DoubleToString(OrderStopLoss(),Digits),DoubleToString(OrderTakeProfit(),Digits),
         DoubleToString(OrderSwap(),2),DoubleToString(OrderProfit()+OrderCommission(),2),
         IntegerToString((int)OrderOpenTime()),IntegerToString(MagicNumber),OrderSymbol());
   }
   FileClose(f);
}
void WriteHistory()
{
   // MT4 exposes the history interval selected in the Account History tab.
   // Python stores each closed trade permanently on its first observation.
   int f=FileOpen(ROOT+"history.csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
   if(f==INVALID_HANDLE)return;
   int n=OrdersHistoryTotal();
   int count=0;
   for(int i=n-1;i>=0 && count<500;i--)
   {
      if(!OrderSelect(i,SELECT_BY_POS,MODE_HISTORY))continue;
      if(OrderMagicNumber()!=MagicNumber || OrderSymbol()!=Symbol())continue;
      if((OrderType()!=OP_BUY && OrderType()!=OP_SELL) || OrderCloseTime()<=0)continue;
      FileWrite(f,IntegerToString(OrderTicket()),OrderType()==OP_BUY?"BUY":"SELL",
         DoubleToString(OrderLots(),5),DoubleToString(OrderOpenPrice(),Digits),
         DoubleToString(OrderClosePrice(),Digits),DoubleToString(OrderProfit(),2),
         DoubleToString(OrderSwap(),2),DoubleToString(OrderCommission(),2),
         IntegerToString((int)OrderOpenTime()),IntegerToString((int)OrderCloseTime()),
         IntegerToString(MagicNumber),OrderSymbol());
      count++;
   }
   FileClose(f);
}
void WriteAdjustments()
{
   int f=FileOpen(ROOT+"balance_adjustments.csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
   if(f==INVALID_HANDLE)return;
   for(int i=OrdersHistoryTotal()-1;i>=0;i--)
   {
      if(!OrderSelect(i,SELECT_BY_POS,MODE_HISTORY))continue;
      int kind=OrderType();
      if(kind!=6 && kind!=7)continue;
      string comment=OrderComment();
      StringReplace(comment,"|"," ");StringReplace(comment,"\r"," ");StringReplace(comment,"\n"," ");
      FileWrite(f,AccountNumber(),OrderTicket(),(int)OrderCloseTime(),DoubleToString(OrderProfit(),2),kind,comment);
   }
   FileClose(f);
}
void ExportOne(string suffix,int timeframe,int limit=150)
{
   int f=FileOpen(ROOT+"bars_"+suffix+".csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
   if(f==INVALID_HANDLE)return;
   int n=MathMin(limit,iBars(Symbol(),timeframe)-1);
   // Exclude shift=0: the current candle is not closed and must not enter an AI analysis.
   for(int shift=n;shift>=1;shift--)
   {
      datetime t=iTime(Symbol(),timeframe,shift);
      if(t<=0)continue;
      FileWrite(f,IntegerToString((int)t),DoubleToString(iOpen(Symbol(),timeframe,shift),Digits),
         DoubleToString(iHigh(Symbol(),timeframe,shift),Digits),DoubleToString(iLow(Symbol(),timeframe,shift),Digits),
         DoubleToString(iClose(Symbol(),timeframe,shift),Digits),IntegerToString((int)iVolume(Symbol(),timeframe,shift)));
   }
   FileClose(f);
}
// Research history is asynchronous; preserve the last complete file.
bool ExportResearch(string suffix,int timeframe)
{
   int n=MathMin(5000,iBars(Symbol(),timeframe)-1);
   if(n<1){iTime(Symbol(),timeframe,1);return false;}
   string dest=ROOT+"bars_"+suffix+".csv",tmp=dest+".tmp";
   int f=FileOpen(tmp,FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
   if(f==INVALID_HANDLE)return false;
   int written=0;
   for(int shift=n;shift>=1;shift--){
      datetime t=iTime(Symbol(),timeframe,shift);
      double o=iOpen(Symbol(),timeframe,shift),h=iHigh(Symbol(),timeframe,shift),l=iLow(Symbol(),timeframe,shift),c=iClose(Symbol(),timeframe,shift);
      if(t<=0 || l<=0 || o<l || c<l || o>h || c>h)continue;
      if(FileWrite(f,IntegerToString((int)t),DoubleToString(o,Digits),DoubleToString(h,Digits),DoubleToString(l,Digits),DoubleToString(c,Digits),IntegerToString((int)iVolume(Symbol(),timeframe,shift)))<=0){FileClose(f);FileDelete(tmp,FILE_COMMON);return false;}
      written++;
   }
   FileClose(f);
   if(written!=n){FileDelete(tmp,FILE_COMMON);return false;}
   if(!FileMove(tmp,FILE_COMMON,dest,FILE_COMMON|FILE_REWRITE)){FileDelete(tmp,FILE_COMMON);return false;}
   return true;
}
void ExportBars(){ExportOne("M5",PERIOD_M5);ExportOne("M15",PERIOD_M15);ExportOne("H1",PERIOD_H1);ExportOne("H4",PERIOD_H4);ExportOne("D1",PERIOD_D1);ExportOne("W1",PERIOD_W1);ExportOne("MN1",PERIOD_MN1);
   static datetime due[6];
   static int cursor=0;
   string names[6]={"research_M1","research_M5","research_M15","research_H1","research_H4","research_D1"};
   int frames[6]={PERIOD_M1,PERIOD_M5,PERIOD_M15,PERIOD_H1,PERIOD_H4,PERIOD_D1};
   datetime now=TimeLocal();
   for(int k=0;k<6;k++){
      int i=(cursor+k)%6;
      if(now<due[i])continue;
      bool ok=ExportResearch(names[i],frames[i]);
      due[i]=now+(ok?900:120);
      if(!ok)Print("FxII research history pending: ",Symbol()," ",names[i]);
      cursor=(i+1)%6;
      break;
   }
}

void Ack(long cmd,bool ok,string code,int ticket)
{
   int f=FileOpen(ROOT+"ack.csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
   if(f==INVALID_HANDLE){Print("Fx_II: could not write ack ",cmd);return;}
   FileWrite(f,IntegerToString(cmd),ok?"OK":"ERROR",code,IntegerToString(ticket));FileClose(f);
}

void ReceiveCommand()
{
   int f=FileOpen(ROOT+"command.csv",FILE_READ|FILE_CSV|FILE_COMMON|FILE_ANSI|FILE_SHARE_READ,'|');
   if(f==INVALID_HANDLE)return;
   // CSV fields are scalar ASCII. Every field is checked independently.
   string idstr=FileReadString(f),token=FileReadString(f),accountstr=FileReadString(f),symbol=FileReadString(f);
   string action=FileReadString(f),lotstr=FileReadString(f),slstr=FileReadString(f),tpstr=FileReadString(f);
   string ticketstr=FileReadString(f),riskstr=FileReadString(f),expiresstr=FileReadString(f),magicstr=FileReadString(f);
   FileClose(f);
   long cmd=StringToInteger(idstr);
   if(cmd<=0)return;
   if(GlobalVariableCheck(gvar) && cmd <= (long)GlobalVariableGet(gvar))return;
   if(token!=secret || (int)StrToInteger(accountstr)!=AccountNumber() || symbol!="USDJPY" || (int)StrToInteger(magicstr)!=MagicNumber)
   {Print("Fx_II ignored invalid command envelope");return;}
   // Consume BEFORE sending to ensure a restart can never send the same order twice.
   GlobalVariableSet(gvar,(double)cmd);GlobalVariablesFlush();
   int expires=(int)StrToInteger(expiresstr);
   if(TimeGMT()>expires || expires-TimeGMT()>120){Ack(cmd,false,"EXPIRED",0);return;}
   if(!IsDemo() || !IsConnected() || !IsTradeAllowed()){Ack(cmd,false,"NOT_TRADABLE",0);return;}
   if(action!="BUY" && action!="SELL" && action!="CLOSE" && action!="MODIFY"){Ack(cmd,false,"BAD_ACTION",0);return;}
   if(action=="MODIFY")
   {
      int ticket=(int)StrToInteger(ticketstr);
      if(!OrderSelect(ticket,SELECT_BY_TICKET) || OrderCloseTime()!=0 || OrderMagicNumber()!=MagicNumber || OrderSymbol()!=Symbol())
      {Ack(cmd,false,"INVALID_TICKET",0);return;}
      RefreshRates();
      double target=NormalizeDouble(StrToDouble(slstr),Digits);
      double distance=(MarketInfo(Symbol(),MODE_STOPLEVEL)+2)*Point;
      bool buy=OrderType()==OP_BUY;
      if((!buy && OrderType()!=OP_SELL) || OrderStopLoss()<=0 || target<=0 ||
         (buy && (target<=OrderStopLoss() || target<=OrderOpenPrice() || target>=Bid-distance)) ||
         (!buy && (target>=OrderStopLoss() || target>=OrderOpenPrice() || target<=Ask+distance)))
      {Ack(cmd,false,"NOT_TIGHTER",ticket);return;}
      ResetLastError();
      bool ok=OrderModify(ticket,OrderOpenPrice(),target,OrderTakeProfit(),0,clrGoldenrod);
      Ack(cmd,ok,ok?"MODIFIED":"MODIFY_"+IntegerToString(GetLastError()),ticket);return;
   }
   if(action=="CLOSE")
   {
      int ticket=(int)StrToInteger(ticketstr);
      if(ticket<=0 || !OrderSelect(ticket,SELECT_BY_TICKET) || OrderCloseTime()!=0 || OrderMagicNumber()!=MagicNumber || OrderSymbol()!=Symbol())
      {Ack(cmd,false,"INVALID_TICKET",0);return;}
      int type=OrderType();
      if(type!=OP_BUY && type!=OP_SELL){Ack(cmd,false,"NOT_MARKET_ORDER",0);return;}
      RefreshRates();
      ResetLastError();
      bool closed=OrderClose(ticket,OrderLots(),type==OP_BUY?Bid:Ask,SlippagePoints,clrGoldenrod);
      if(!closed){Ack(cmd,false,"CLOSE_"+IntegerToString(GetLastError()),ticket);return;}
      Ack(cmd,true,"CLOSED",ticket);return;
   }
   double lots=StrToDouble(lotstr),sl=StrToDouble(slstr),tp=StrToDouble(tpstr),claimedRisk=StrToDouble(riskstr);
   if(lots<=0 || sl<=0 || tp<=0 || claimedRisk<=0 || claimedRisk>AbsoluteMaxRiskPercent)
   {Ack(cmd,false,"BAD_ORDER_FIELDS",0);return;}
   // One FXII position maximum. Other EAs/user positions are not touched.
   for(int i=OrdersTotal()-1;i>=0;i--)
   {
      if(OrderSelect(i,SELECT_BY_POS,MODE_TRADES) && OrderMagicNumber()==MagicNumber && OrderSymbol()==Symbol() && (OrderType()==OP_BUY || OrderType()==OP_SELL))
      {Ack(cmd,false,"POSITION_EXISTS",0);return;}
   }
   double step=MarketInfo(Symbol(),MODE_LOTSTEP),minlot=MarketInfo(Symbol(),MODE_MINLOT),maxlot=MarketInfo(Symbol(),MODE_MAXLOT);
   double tv=MarketInfo(Symbol(),MODE_TICKVALUE),ts=MarketInfo(Symbol(),MODE_TICKSIZE);
   if(step<=0 || tv<=0 || ts<=0 || lots<minlot-1e-8 || lots>maxlot+1e-8 || MathAbs(lots/step-MathRound(lots/step))>1e-5)
   {Ack(cmd,false,"BAD_LOT",0);return;}
   RefreshRates();
   double pip=(Digits==2 || Digits==3)?0.01:0.0001;
   if((Ask-Bid)/pip>AbsoluteMaxSpreadPips){Ack(cmd,false,"SPREAD_LIMIT",0);return;}
   if(QuoteAgeSeconds()>120){Ack(cmd,false,"STALE_QUOTE",0);return;}
   double price=action=="BUY"?Ask:Bid;
   int type=action=="BUY"?OP_BUY:OP_SELL;
   double minDistance=(MarketInfo(Symbol(),MODE_STOPLEVEL)+2)*Point;
   if((type==OP_BUY && (sl>=Bid-minDistance || tp<=Bid+minDistance)) ||
      (type==OP_SELL && (sl<=Ask+minDistance || tp>=Ask-minDistance)))
   {Ack(cmd,false,"INVALID_STOPS",0);return;}
   double contractSize=MarketInfo(Symbol(),MODE_LOTSIZE);
   double priceTick=SymbolInfoDouble(Symbol(),SYMBOL_TRADE_TICK_SIZE);
   if(AccountCurrency()!="JPY" || MathAbs(contractSize-100000.0)>0.01 || MathAbs(Point-0.001)>0.00000001 || priceTick<Point-1e-10 || MathAbs(tv-priceTick*contractSize)>MathMax(0.01,priceTick*contractSize*0.01))
   {Ack(cmd,false,"CONTRACT_UNIT_MISMATCH",0);return;}
   double lossPerLot=MathAbs(price-sl)*contractSize;
   double actualRisk=100.0*lossPerLot*lots/AccountEquity();
   if(AccountEquity()<=0 || actualRisk>AbsoluteMaxRiskPercent || actualRisk>claimedRisk+0.05)
   {Ack(cmd,false,"RISK_LIMIT",0);return;}
   double projectedFreeMargin=AccountFreeMarginCheck(Symbol(),type,lots);
   if(projectedFreeMargin < AccountEquity()*0.50){Ack(cmd,false,"NO_MARGIN_BUFFER",0);return;}
   ResetLastError();
   int ticket=OrderSend(Symbol(),type,lots,price,SlippagePoints,NormalizeDouble(sl,Digits),NormalizeDouble(tp,Digits),
      "FXII#"+IntegerToString(cmd),MagicNumber,0,type==OP_BUY?clrMediumSeaGreen:clrTomato);
   if(ticket<0){Ack(cmd,false,"SEND_"+IntegerToString(GetLastError()),0);return;}
   Ack(cmd,true,"OPENED",ticket);
}


// Diagnostic only: AccountFreeMarginCheck does not place an order.
void WriteMarginEvidence()
{
   if(!IsDemo() || !IsConnected() || QuoteAgeSeconds()>120)return;
   double lot=MarketInfo(Symbol(),MODE_MINLOT);
   double free=AccountFreeMargin();
   ResetLastError();
   double buy=AccountFreeMarginCheck(Symbol(),OP_BUY,lot);
   int be=GetLastError();
   ResetLastError();
   double sell=AccountFreeMarginCheck(Symbol(),OP_SELL,lot);
   int se=GetLastError();
   int f=FileOpen(ROOT+"margin.csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
   if(f==INVALID_HANDLE)return;
   FileWrite(f,AccountNumber(),AccountServer(),Symbol(),(int)TimeGMT(),AccountCurrency(),
      DoubleToString(lot,5),DoubleToString(free,2),DoubleToString(buy,2),DoubleToString(sell,2),
      be,se,OrdersTotal(),AccountLeverage(),DoubleToString(MarketInfo(Symbol(),MODE_MARGINREQUIRED),2));
   FileClose(f);
}
