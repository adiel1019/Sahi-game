"""Generate Android Studio and XcodeGen projects for Sahi's live game.
Run from the repository root: python native/build_mobile.py
The apps use the same HTTPS backend and preserve local web storage within each app.
"""
from pathlib import Path
import importlib.util, base64, json
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"native"/"generated"
spec=importlib.util.spec_from_file_location("sahi_server",ROOT/"server.py")
server=importlib.util.module_from_spec(spec);spec.loader.exec_module(server)
ICON=base64.b64decode(server.PWA_ASSETS["/app-icon-512.png"][1])
def write(path,content):
    dest=OUT/path;dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(content if isinstance(content,bytes) else content.encode("utf-8"))
write("android/settings.gradle",'''pluginManagement {
    repositories { google(); mavenCentral(); gradlePluginPortal() }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories { google(); mavenCentral() }
}
rootProject.name = 'SahiRace'
include ':app'
''')
write("android/build.gradle",'''plugins {
    id 'com.android.application' version '8.8.2' apply false
}
''')
write("android/app/build.gradle",'''plugins { id 'com.android.application' }
android {
    namespace 'org.sahigame.race'
    compileSdk 35
    defaultConfig {
        applicationId 'org.sahigame.race'
        minSdk 24
        targetSdk 35
        versionCode 1
        versionName '1.0'
    }
}
''')
write("android/app/src/main/AndroidManifest.xml",'''<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.INTERNET"/>
    <application android:theme="@android:style/Theme.Material.NoActionBar" android:label="מרוץ החסד" android:icon="@drawable/app_icon" android:usesCleartextTraffic="false" android:allowBackup="false" android:supportsRtl="true">
      <activity android:name=".MainActivity" android:exported="true" android:screenOrientation="portrait">
        <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
      </activity>
    </application>
</manifest>
''')
write("android/app/src/main/res/drawable-nodpi/app_icon.png",ICON)
write("android/app/src/main/java/org/sahigame/race/MainActivity.java",'''package org.sahigame.race;
import android.app.Activity;
import android.os.Bundle;
import android.os.Build;
import android.graphics.Color;
import android.graphics.Insets;
import android.view.WindowInsets;
import android.view.View;
import android.webkit.*;
import android.net.Uri;
import android.widget.*;
public final class MainActivity extends Activity {
  private static final String HOME="https://sahi-race.onrender.com/";
  private WebView web;
  private LinearLayout fallback;
  private boolean allowed(Uri u) {
    return "https".equals(u.getScheme()) && "sahi-race.onrender.com".equals(u.getHost()) && (u.getPort()==-1 || u.getPort()==443);
  }
  @Override public void onCreate(Bundle state){
    super.onCreate(state);
    FrameLayout root=new FrameLayout(this); root.setBackgroundColor(Color.rgb(13,30,64));
    if(Build.VERSION.SDK_INT>=30){
      getWindow().setDecorFitsSystemWindows(false);
      root.setOnApplyWindowInsetsListener((v,insets)->{
        Insets i=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
        v.setPadding(i.left,i.top,i.right,i.bottom);return insets;
      });
    }
    setContentView(root);
    web=new WebView(this);
    web.setBackgroundColor(Color.rgb(13,30,64));
    root.addView(web,new FrameLayout.LayoutParams(-1,-1));
    WebSettings s=web.getSettings();
    s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);
    s.setAllowFileAccess(false);s.setAllowContentAccess(false);
    s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
    s.setUserAgentString(s.getUserAgentString()+" SahiNative/1.0");
    WebView.setWebContentsDebuggingEnabled(false);
    fallback=new LinearLayout(this);fallback.setOrientation(LinearLayout.VERTICAL);fallback.setGravity(17);fallback.setPadding(24,24,24,24);fallback.setBackgroundColor(Color.rgb(13,30,64));
    TextView message=new TextView(this);message.setText("אין חיבור למשחק כרגע. בדקו את האינטרנט ונסו שוב.");message.setTextColor(Color.WHITE);message.setGravity(17);message.setTextSize(20);
    Button retry=new Button(this);retry.setText("ניסיון נוסף");retry.setOnClickListener(v->{fallback.setVisibility(View.GONE);web.loadUrl(HOME);});
    fallback.addView(message);fallback.addView(retry);root.addView(fallback,new FrameLayout.LayoutParams(-1,-1));fallback.setVisibility(View.GONE);
    web.setWebViewClient(new WebViewClient(){
      @Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest request){return !allowed(request.getUrl());}
      @Override public void onReceivedError(WebView view,WebResourceRequest req,WebResourceError error){if(req.isForMainFrame())fallback.setVisibility(View.VISIBLE);}
      @Override public void onReceivedHttpError(WebView view,WebResourceRequest req,WebResourceResponse error){if(req.isForMainFrame())fallback.setVisibility(View.VISIBLE);}
      @Override public void onReceivedSslError(WebView view,SslErrorHandler handler,android.net.http.SslError error){handler.cancel();fallback.setVisibility(View.VISIBLE);}
    });
    web.loadUrl(HOME);
  }
  @Override protected void onPause(){super.onPause();web.onPause();}
  @Override protected void onResume(){super.onResume();if(web!=null)web.onResume();}
  @Override public void onBackPressed(){if(web.canGoBack())web.goBack();else super.onBackPressed();}
  @Override protected void onDestroy(){if(web!=null)web.destroy();super.onDestroy();}
}
''')
# XcodeGen configuration; a Mac with Xcode and XcodeGen is needed to build/sign.
write("ios/project.yml",'''name: SahiRace
options:
  bundleIdPrefix: org.sahigame
  deploymentTarget:
    iOS: "16.0"
targets:
  SahiRace:
    type: application
    platform: iOS
    sources: [SahiRace]
    settings:
      base:
        PRODUCT_BUNDLE_IDENTIFIER: org.sahigame.race
        GENERATE_INFOPLIST_FILE: YES
        INFOPLIST_KEY_CFBundleDisplayName: "מרוץ החסד"
        INFOPLIST_KEY_UILaunchScreen_Generation: YES
        INFOPLIST_KEY_UISupportedInterfaceOrientations_iPhone: UIInterfaceOrientationPortrait
        ASSETCATALOG_COMPILER_APPICON_NAME: AppIcon
        TARGETED_DEVICE_FAMILY: "1"
        MARKETING_VERSION: "1.0"
        CURRENT_PROJECT_VERSION: "1"
        SWIFT_VERSION: "5.0"
''')
write("ios/SahiRace/SahiRaceApp.swift",'''import SwiftUI
import WebKit

@main struct SahiRaceApp: App {
    var body: some Scene { WindowGroup { GameView().background(Color(red: 0.05, green: 0.12, blue: 0.25)) } }
}

struct GameView: UIViewRepresentable {
    let home = URL(string: "https://sahi-race.onrender.com/")!
    func makeCoordinator() -> Coordinator { Coordinator() }
    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.applicationNameForUserAgent = "SahiNative/1.0"
        let web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = context.coordinator
        web.isOpaque = false
        web.backgroundColor = UIColor(red: 0.05, green: 0.12, blue: 0.25, alpha: 1)
        web.scrollView.bounces = false
        web.load(URLRequest(url: home))
        return web
    }
    func updateUIView(_ web: WKWebView, context: Context) {}
    final class Coordinator: NSObject, WKNavigationDelegate {
        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            let url = action.request.url
            decisionHandler(url?.scheme == "https" && url?.host == "sahi-race.onrender.com" && (url?.port == nil || url?.port == 443) ? .allow : .cancel)
        }
        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            if (error as NSError).code == NSURLErrorCancelled { return }
            webView.loadHTMLString("<html lang='he' dir='rtl'><meta name='viewport' content='width=device-width, initial-scale=1'><body style='background:#0d1e40;color:white;font:20px Arial;text-align:center;padding:32px'><h1>מרוץ החסד</h1><p>בדקו את החיבור לאינטרנט.</p><a style='color:#ffd36a' href='https://sahi-race.onrender.com/'>ניסיון נוסף</a></body></html>", baseURL: nil)
        }
    }
}
''')
# iOS icon must be opaque 1024x1024; generate with Pillow from the original PNG.
from PIL import Image
from io import BytesIO
b=BytesIO();Image.open(BytesIO(ICON)).convert("RGB").resize((1024,1024),Image.Resampling.LANCZOS).save(b,format="PNG")
write("ios/SahiRace/Assets.xcassets/AppIcon.appiconset/AppIcon.png",b.getvalue())
write("ios/SahiRace/Assets.xcassets/Contents.json",json.dumps({"info":{"author":"xcode","version":1}}))
write("ios/SahiRace/Assets.xcassets/AppIcon.appiconset/Contents.json",json.dumps({"images":[{"filename":"AppIcon.png","idiom":"universal","platform":"ios","size":"1024x1024"}],"info":{"author":"xcode","version":1}}))
print("Generated Android and iOS source projects in",OUT)
