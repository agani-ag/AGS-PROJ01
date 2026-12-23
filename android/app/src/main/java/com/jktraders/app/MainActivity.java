package com.jktraders.app;

import android.annotation.SuppressLint;
import android.content.Intent;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.DownloadListener;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.ProgressBar;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout;

import java.io.ByteArrayOutputStream;
import java.io.FileInputStream;
import java.io.FileOutputStream;

public class MainActivity extends AppCompatActivity {

    private static final String SNAP_FILE = "dashboard_offline.html";

    // Builds a self-contained snapshot of the current page: clones the DOM,
    // inlines every stylesheet, strips <script>/<link>, and hands the HTML to
    // the native side via the AndroidCache bridge.
    private static final String SNAPSHOT_JS =
        "(function(){try{" +
        "var css='';" +
        "for(var i=0;i<document.styleSheets.length;i++){try{var r=document.styleSheets[i].cssRules;" +
        "for(var j=0;j<r.length;j++){css+=r[j].cssText+'\\n';}}catch(e){}}" +
        "var h=document.documentElement.cloneNode(true);" +
        "var rm=h.querySelectorAll('script,link[rel=\"stylesheet\"]');" +
        "for(var k=0;k<rm.length;k++){rm[k].parentNode.removeChild(rm[k]);}" +
        "var st=document.createElement('style');st.appendChild(document.createTextNode(css));" +
        "h.getElementsByTagName('head')[0].appendChild(st);" +
        "var out='<!DOCTYPE html>'+h.outerHTML;" +
        "if(window.AndroidCache&&AndroidCache.saveSnapshot){AndroidCache.saveSnapshot(out);}" +
        "}catch(e){}})();";

    private WebView web;
    private SwipeRefreshLayout swipe;
    private ProgressBar progress;
    private View offline;
    private String startUrl;
    private boolean loadError = false;
    private boolean showingSnapshot = false;
    // True while we are showing the cached dashboard because the network/server
    // is unreachable. In this mode we block all navigation to other pages.
    private boolean offlineMode = false;

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        startUrl = getString(R.string.start_url);
        web = findViewById(R.id.webview);
        swipe = findViewById(R.id.swipe);
        progress = findViewById(R.id.progress);
        offline = findViewById(R.id.offline);
        findViewById(R.id.retry).setOnClickListener(v -> reload());

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setMediaPlaybackRequiresUserGesture(false);

        // Native bridge so the page can hand us an offline snapshot to store.
        web.addJavascriptInterface(new CacheBridge(), "AndroidCache");

        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                progress.setProgress(newProgress);
                progress.setVisibility(newProgress < 100 ? View.VISIBLE : View.GONE);
            }
        });

        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView view, String url, Bitmap favicon) {
                if (!showingSnapshot) {
                    loadError = false;
                }
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String host = uri.getHost();
                boolean ours = host != null
                    && host.endsWith("microman5000.pythonanywhere.com");
                // Offline: the dashboard is all we have. Block every navigation so
                // the user never lands on a broken "page not available" screen.
                if (ours && offlineMode) {
                    Toast.makeText(MainActivity.this,
                        "No internet \u2014 showing the last saved dashboard",
                        Toast.LENGTH_SHORT).show();
                    return true;
                }
                if (ours) {
                    return false;  // keep our own site inside the app
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));  // external link
                } catch (Exception ignored) {
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request,
                                        android.webkit.WebResourceError error) {
                // Main document failed = offline / server unreachable. Immediately
                // fall back to the saved dashboard instead of the browser's own
                // "webpage not available" error page.
                if (request.isForMainFrame() && !showingSnapshot) {
                    loadError = true;
                    offlineMode = true;
                    view.post(new Runnable() {
                        @Override
                        public void run() {
                            if (!loadSnapshotIfAvailable()) {
                                showOffline(true);
                            }
                        }
                    });
                }
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                swipe.setRefreshing(false);

                // The offline snapshot itself just finished loading: it already
                // carries body.offline (banner + OFFLINE badge). Stay here.
                if (showingSnapshot) {
                    showingSnapshot = false;
                    offlineMode = true;
                    showOffline(false);
                    return;
                }

                // A main-frame error already triggered the snapshot fallback above.
                if (loadError) {
                    return;
                }

                // Live load succeeded: back online, navigation allowed again.
                offlineMode = false;
                showOffline(false);
                String path = Uri.parse(url).getPath();
                if (path == null || path.isEmpty() || path.equals("/")) {
                    view.evaluateJavascript(SNAPSHOT_JS, null);
                }
            }
        });

        // Downloads (e.g. a PDF bill) open in the device browser / viewer.
        web.setDownloadListener(new DownloadListener() {
            @Override
            public void onDownloadStart(String url, String userAgent, String contentDisposition,
                                        String mimetype, long contentLength) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                } catch (Exception ignored) {
                }
            }
        });

        swipe.setOnRefreshListener(this::reload);
        swipe.setColorSchemeResources(R.color.brand_green);

        if (savedInstanceState != null) {
            web.restoreState(savedInstanceState);
        } else {
            web.loadUrl(startUrl);
        }
    }

    private void reload() {
        showOffline(false);
        loadError = false;
        web.loadUrl(startUrl);
    }

    private void showOffline(boolean show) {
        offline.setVisibility(show ? View.VISIBLE : View.GONE);
        web.setVisibility(show ? View.GONE : View.VISIBLE);
        if (show) {
            swipe.setRefreshing(false);
        }
    }

    // ---- offline snapshot storage -------------------------------------------

    private class CacheBridge {
        @JavascriptInterface
        public void saveSnapshot(String html) {
            if (html != null && html.length() > 200) {
                writeSnapshot(html);
            }
        }
    }

    private void writeSnapshot(String html) {
        try (FileOutputStream fos = openFileOutput(SNAP_FILE, MODE_PRIVATE)) {
            fos.write(html.getBytes("UTF-8"));
        } catch (Exception ignored) {
        }
    }

    private String readSnapshot() {
        try (FileInputStream fis = openFileInput(SNAP_FILE)) {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[4096];
            int n;
            while ((n = fis.read(buf)) > 0) {
                bo.write(buf, 0, n);
            }
            return bo.toString("UTF-8");
        } catch (Exception e) {
            return null;
        }
    }

    private boolean loadSnapshotIfAvailable() {
        String html = readSnapshot();
        if (html == null) {
            return false;
        }
        // Mark the saved page as offline up-front so the "No Internet" banner and
        // the OFFLINE badge show immediately, without relying on injected JS.
        if (html.contains("<body") && !html.contains("class=\"offline")) {
            html = html.replaceFirst("<body(\\s|>)", "<body class=\"offline\"$1");
        }
        showingSnapshot = true;
        showOffline(false);
        // Base URL = the site so the page keeps its origin; everything it needs
        // (CSS) is already inlined, so nothing hits the network.
        web.loadDataWithBaseURL(startUrl, html, "text/html", "UTF-8", startUrl);
        return true;
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK && web.canGoBack()) {
            web.goBack();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        web.saveState(outState);
    }
}
