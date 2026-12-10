//+------------------------------------------------------------------+
//| Fx_II_Bridge.mq4  USDJPY DEMO ONLY  /  Windows MT4                |
//| Executes at most once per persisted command id.                  |
//+------------------------------------------------------------------+
#property strict
#property version "1.050"
#property description "Fx_II read-only demo observer for AUDJPY, MXNJPY or AUDUSD"

input int MagicNumber = 260112;
input int PollSeconds = 5;
string ROOT="";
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
   if((Symbol()!="AUDJPY" && Symbol()!="MXNJPY" && Symbol()!="AUDUSD") || !IsDemo() || (int)AccountInfoInteger(ACCOUNT_TRADE_MODE)!=ACCOUNT_TRADE_MODE_DEMO)
   {
      Print("Fx_II REFUSED: attach only to AUDJPY, MXNJPY or AUDUSD on a demo account");
      return(INIT_FAILED);
   }
   if(MagicNumber!=260112 || PollSeconds<5)return(INIT_FAILED);
   FolderCreate("Fx_II",FILE_COMMON);
   FolderCreate("Fx_II\\observe",FILE_COMMON);
   FolderCreate("Fx_II\\observe\\"+Symbol(),FILE_COMMON);
   ROOT="Fx_II\\observe\\"+Symbol()+"\\";
   EventSetTimer(MathMax(1,PollSeconds));
   Print("Fx_II bridge initialized. Read-only observer / account ",AccountNumber());
   WriteState(); WritePositions(); WriteHistory(); WriteAdjustments(); ExportBars();
   return(INIT_SUCCEEDED);
}
void OnDeinit(const int reason){EventKillTimer();}
void OnTick(){lastQuoteTick=GetTickCount();quoteSeen=true;} // I/O is timer-driven.
void OnTimer()
{
   if(!IsDemo() || (Symbol()!="AUDJPY" && Symbol()!="MXNJPY" && Symbol()!="AUDUSD"))return;
   WriteState();WritePositions();WriteMarginEvidence();
   if(TimeLocal()-lastBars>=60){ExportBars();WriteHistory();WriteAdjustments();lastBars=TimeLocal();}
   // No command reader or order functions in this observer.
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
      DoubleToString(AccountEquity(),2),DoubleToString(AccountFreeMargin(),2),"0",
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
void ExportBars(){ExportOne("M5",PERIOD_M5);ExportOne("M15",PERIOD_M15);ExportOne("H1",PERIOD_H1);ExportOne("H4",PERIOD_H4);ExportOne("D1",PERIOD_D1);ExportOne("W1",PERIOD_W1);ExportOne("MN1",PERIOD_MN1);
   static datetime lastResearch=0;
   if(TimeLocal()-lastResearch>=900){
      ExportOne("research_M1",PERIOD_M1,5000);ExportOne("research_M5",PERIOD_M5,5000);ExportOne("research_M15",PERIOD_M15,5000);ExportOne("research_H1",PERIOD_H1,5000);ExportOne("research_H4",PERIOD_H4,5000);ExportOne("research_D1",PERIOD_D1,5000);lastResearch=TimeLocal();
   }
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
