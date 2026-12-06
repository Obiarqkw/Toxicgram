package com.exteragram.messenger.preferences

import android.annotation.SuppressLint
import android.content.Context
import android.net.Uri
import android.view.View
import android.webkit.*
import android.widget.FrameLayout
import org.json.JSONArray
import org.json.JSONObject
import org.telegram.messenger.R
import org.telegram.messenger.UserConfig
import org.telegram.ui.ActionBar.ActionBar
import org.telegram.ui.ActionBar.BaseFragment
import java.util.Locale
import java.io.ByteArrayInputStream

/** Native container for the same-origin Studio. No JavaScript bridge, no file access,
 * no Telegram account credentials; only the separately verified PowerNFT bearer. */
class PowerNftStudioActivity(account: Int) : BaseFragment() {
    init { setCurrentAccount(account) }
    private var web: WebView? = null
    private var expectedUid: Long = 0
    private var ready = false
    private val studioUrl = PowerNftSync.BASE + "/studio"
    private val host = "powernft-api-production.up.railway.app"
    private fun isStudio(uri: Uri): Boolean =
        uri.scheme == "https" && uri.host == host && uri.port in listOf(-1,443) &&
            uri.path == "/studio" && uri.query == null && uri.fragment == null && uri.userInfo == null
    private fun isAllowed(uri: Uri): Boolean =
        uri.scheme == "https" && uri.host == host && uri.port in listOf(-1,443) && uri.userInfo == null &&
            (uri.path == "/studio" || uri.path == "/studio.js" || uri.path == "/studio.css" ||
                uri.path == "/v1/admin/support" || uri.path == "/v2/studio" || uri.path?.startsWith("/v2/studio/") == true)
    private fun auth(): String? {
        val c = parentActivity ?: return null
        if (expectedUid <= 0 || UserConfig.getInstance(currentAccount).getClientUserId() != expectedUid) return null
        return c.getSharedPreferences("powernft_auth_" + expectedUid, Context.MODE_PRIVATE).getString("token",null)
    }
    private fun drafts(): JSONArray {
        val a = PowerNftDesigns.local(this)
        for (i in 0 until a.length()) {
            val d = a.optJSONObject(i) ?: continue
            d.put("gift_id", d.optLong("gift_id").toString())
        }
        return a
    }
    private fun connect(w: WebView) {
        if (!isStudio(Uri.parse(w.url ?: ""))) return
        val t = auth() ?: return
        val data = drafts()
        val locale = Locale.getDefault().language
        val script = "window.PowerNFTConnect&&window.PowerNFTConnect(" + JSONObject.quote(t) + "," + expectedUid +
            "," + data.toString() + "," + JSONObject.quote(locale) + ");"
        w.evaluateJavascript(script, null)
    }
    private fun updateDrafts() {
        val w = web ?: return
        if (ready && auth() != null && isStudio(Uri.parse(w.url ?: ""))) {
            w.evaluateJavascript("window.PowerNFTDrafts&&window.PowerNFTDrafts(" + drafts().toString() + ");", null)
        }
    }
    private fun nativeRequest(uri: Uri) {
        if (auth() == null || isFinished || isPaused) return
        when (uri.host) {
            "catalog" -> PowerNftDesigns.catalog(this) { updateDrafts() }
            "link" -> PowerNftDesigns.fromLink(this) { updateDrafts() }
            "preview" -> {
                val raw = uri.pathSegments.singleOrNull() ?: return
                if (raw.length > 2000) return
                val d = try { JSONObject(raw) } catch (_: Exception) { return }
                if (d.optLong("gift_id") <= 0 || d.optInt("number") !in 1..999999999) return
                if (listOf("title","model","backdrop","pattern").any { d.optString(it).length !in 1..150 }) return
                PowerNftDesigns.collection(this, JSONArray().put(d), false)
            }
        }
    }
    @SuppressLint("SetJavaScriptEnabled")
    override fun createView(context: Context): View {
        expectedUid = UserConfig.getInstance(currentAccount).getClientUserId()
        actionBar.setTitle("PowerNFT Studio")
        actionBar.setBackButtonImage(R.drawable.ic_ab_back)
        actionBar.setActionBarMenuOnItemClick(object : ActionBar.ActionBarMenuOnItemClick() {
            override fun onItemClick(id: Int) { if (id == -1) finishFragment() }
        })
        val frame = FrameLayout(context)
        val w = WebView(context)
        web = w
        w.settings.javaScriptEnabled = true
        w.settings.domStorageEnabled = false
        w.settings.allowFileAccess = false
        w.settings.allowContentAccess = false
        w.settings.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
        w.settings.javaScriptCanOpenWindowsAutomatically = false
        w.settings.setSupportMultipleWindows(false)
        w.settings.cacheMode = WebSettings.LOAD_NO_CACHE
        CookieManager.getInstance().setAcceptThirdPartyCookies(w,false)
        w.webViewClient = object : WebViewClient() {
            private fun route(uri: Uri): Boolean {
                if (uri.scheme == "powernft") {
                    nativeRequest(uri)
                    return true
                }
                return !isStudio(uri)
            }
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean =
                if (request.isForMainFrame) route(request.url) else true
            @Deprecated("Legacy Android WebView")
            override fun shouldOverrideUrlLoading(view: WebView, url: String): Boolean = route(Uri.parse(url))
            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
                if (isAllowed(request.url)) return null
                return WebResourceResponse("text/plain","utf-8",403,"Forbidden",emptyMap(),ByteArrayInputStream(ByteArray(0)))
            }
            override fun onPageFinished(view: WebView, url: String) {
                if (!isStudio(Uri.parse(url)) || isFinished) return
                ready = true
                connect(view)
            }
        }
        frame.addView(w,FrameLayout.LayoutParams(-1,-1))
        fragmentView = frame
        w.loadUrl(studioUrl)
        return frame
    }
    override fun onResume() {
        super.onResume()
        if (auth() == null && expectedUid > 0) { finishFragment(); return }
        web?.onResume()
        updateDrafts()
    }
    override fun onPause() { web?.onPause();super.onPause() }
    override fun onFragmentDestroy() {
        ready = false
        web?.let { w ->
            w.stopLoading()
            w.clearHistory()
            (w.parent as? android.view.ViewGroup)?.removeView(w)
            w.destroy()
        }
        web = null
        super.onFragmentDestroy()
    }
}
