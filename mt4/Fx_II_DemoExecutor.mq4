#property strict
#property version "1.000"
#property description "Rakuten demo execution protocol preflight; no order calls"
input bool EnableDemoExecution=false;
input int PollSeconds=2;
string ROOT="Fx_II\\demo_v040\\";
bool DemoOK(){return IsDemo() && AccountInfoInteger(ACCOUNT_TRADE_MODE)==ACCOUNT_TRADE_MODE_DEMO && AccountServer()=="RakutenSecurities-Demo" && AccountCurrency()=="JPY";}
int OnInit(){
 if(!DemoOK() || Symbol()!="USDJPY" || PollSeconds<1 || EnableDemoExecution)return INIT_FAILED;
 FolderCreate("Fx_II",FILE_COMMON);FolderCreate("Fx_II\\demo_v040",FILE_COMMON);
 EventSetTimer(PollSeconds);return INIT_SUCCEEDED;
}
void OnDeinit(const int reason){EventKillTimer();}
void OnTimer(){
 if(!DemoOK())return;
 int f=FileOpen(ROOT+"executor.csv",FILE_WRITE|FILE_CSV|FILE_COMMON|FILE_ANSI,'|');
 if(f==INVALID_HANDLE)return;
 FileWrite(f,AccountNumber(),AccountServer(),(int)TimeGMT(),"0",IsTradeAllowed()?"1":"0",OrdersTotal(),"1.000",AccountCurrency());
 FileClose(f);
}
