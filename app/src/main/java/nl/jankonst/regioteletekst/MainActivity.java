package nl.jankonst.regioteletekst;
import android.app.Activity;
import android.os.Bundle;
import android.webkit.*;
public class MainActivity extends Activity {
 private static final String HOME="https://jankonst.nl/Tekst/index.html";
 private WebView web;
 @Override public void onCreate(Bundle state){
  super.onCreate(state);
  getWindow().setStatusBarColor(0xFF111111);
  getWindow().setNavigationBarColor(0xFF111111);
  web=new WebView(this); web.setBackgroundColor(0xFF111111);
  WebSettings s=web.getSettings(); s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true);
  s.setLoadWithOverviewMode(true); s.setUseWideViewPort(true); s.setSupportZoom(true);
  s.setBuiltInZoomControls(true); s.setDisplayZoomControls(false);
  web.setWebChromeClient(new WebChromeClient());
  web.setWebViewClient(new WebViewClient(){
   @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r){
    String h=r.getUrl().getHost(); return h==null || !(h.equals("jankonst.nl") || h.endsWith(".jankonst.nl"));
   }
  });
  setContentView(web); if(state==null) web.loadUrl(HOME); else web.restoreState(state);
 }
 @Override protected void onSaveInstanceState(Bundle out){web.saveState(out);super.onSaveInstanceState(out);}
 @Override public void onBackPressed(){if(web!=null&&web.canGoBack())web.goBack();else super.onBackPressed();}
}
