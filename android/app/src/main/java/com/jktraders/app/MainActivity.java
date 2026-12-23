package com.jktraders.app;

import android.annotation.SuppressLint;
import android.content.Intent;
import android.graphics.Bitmap;
import android.net.Uri;
import android.os.Bundle;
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

import androidx.activity.OnBackPressedCallback;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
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
        // Only ever save the real, logged-in dashboard (never an error page).
        "if(!document.querySelector('.balance-card')){return;}" +
        "var css='';" +
        "for(var i=0;i<document.styleSheets.length;i++){try{var r=document.styleSheets[i].cssRules;" +
        "for(var j=0;j<r.length;j++){css+=r[j].cssText+'\\n';}}catch(e){}}" +
        "var h=document.documentElement.cloneNode(true);" +
        "var rm=h.querySelectorAll('script,link');" +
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
    // Set by the page: side menu open / finger inside a scrolled box.
    private volatile boolean pullBlocked = false;

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        // Android 15+ draws apps edge-to-edge: keep the page below the status bar
        // (white bar, dark icons, like the original app) and above the keyboard.
        View root = findViewById(android.R.id.content);
        WindowCompat.getInsetsController(getWindow(), root).setAppearanceLightStatusBars(true);
        getWindow().setStatusBarColor(android.graphics.Color.WHITE);
        ViewCompat.setOnApplyWindowInsetsListener(root, (v, insets) -> {
            Insets bars = insets.getInsets(WindowInsetsCompat.Type.systemBars());
            Insets ime = insets.getInsets(WindowInsetsCompat.Type.ime());
            v.setPadding(bars.left, bars.top, bars.right, ime.bottom);
            return WindowInsetsCompat.CONSUMED;
        });

        // Back steps back through pages. Android 16 no longer sends the Back
        // key to onKeyDown, so this uses the back-dispatcher API instead.
        // Offline we only have the dashboard: Back closes the app rather than
        // stepping back into a page that cannot load.
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                if (!offlineMode && web.canGoBack()) {
                    web.goBack();
                } else {
                    setEnabled(false);
                    getOnBackPressedDispatcher().onBackPressed();
                    setEnabled(true);
                }
            }
        });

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
        web.addJavascriptInterface(new PullBridge(), "AndroidPull");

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
                pullBlocked = false;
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
                swipe.setEnabled(view.getScrollY() == 0);

                // The offline snapshot itself just finished loading: it already
                // carries body.offline (banner + OFFLINE badge). Stay here.
                if (showingSnapshot) {
                    showingSnapshot = false;
                    offlineMode = true;
                    showOffline(false);
                    // Drop history so Back can never walk into the failed page.
                    view.clearHistory();
                    return;
                }

                // A main-frame error already triggered the snapshot fallback above.
                if (loadError) {
                    return;
                }

                // Make sure this really is one of our pages (each has #net-bar). A
                // browser error page re-shown from history/cache is not, and must
                // never be treated as "online" or saved as the dashboard.
                final String finishedUrl = url;
                view.evaluateJavascript("!!document.getElementById('net-bar')", value -> {
                    if (!"true".equals(value)) {
                        offlineMode = true;
                        if (!showingSnapshot && !loadSnapshotIfAvailable()) {
                            showOffline(true);
                        }
                        return;
                    }
                    // Live load succeeded: back online, navigation allowed again.
                    offlineMode = false;
                    showOffline(false);
                    String path = Uri.parse(finishedUrl).getPath();
                    if (path == null || path.isEmpty() || path.equals("/")) {
                        view.evaluateJavascript(SNAPSHOT_JS, null);
                    }
                });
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
        // Pull-to-refresh only when the page is really at the top, and only
        // for a gesture that STARTED at the top: scrolling back up from lower
        // down no longer reloads the page. It also needs a longer pull.
        swipe.setOnChildScrollUpCallback((parent, child) -> pullBlocked || web.getScrollY() > 0);
        swipe.setDistanceToTriggerSync((int) (160 * getResources().getDisplayMetrics().density));
        // Enabled only while the page sits at the top. A gesture that starts
        // lower down is ignored by the refresh layout for its whole length,
        // even when it scrolls the page back up to the top.
        web.setOnScrollChangeListener((v, x, y, oldX, oldY) -> swipe.setEnabled(y == 0));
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

    /** Lets the page pause pull-to-refresh (side menu open, inner box scrolled). */
    private class PullBridge {
        @JavascriptInterface
        public void block(boolean on) {
            pullBlocked = on;
        }
    }

    private class CacheBridge {
        @JavascriptInterface
        public void saveSnapshot(String html) {
            if (isValidSnapshot(html)) {
                writeSnapshot(html);
            }
        }
    }

    /** A usable snapshot is the real dashboard, never a browser error page. */
    private static boolean isValidSnapshot(String html) {
        return html != null
            && html.length() > 1000
            && html.contains("balance-card")
            && !html.contains("net::ERR")
            && !html.contains("Webpage not available");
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
        if (!isValidSnapshot(html)) {
            // Missing or corrupt (e.g. an old build saved an error page): discard
            // it and fall back to the native offline screen instead.
            deleteFile(SNAP_FILE);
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
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        web.saveState(outState);
    }
}
