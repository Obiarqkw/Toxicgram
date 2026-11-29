package org.telegram.ui;

import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;

import org.telegram.messenger.ApplicationLoader;
import org.telegram.messenger.R;

public class LauncherIconController {
    public static void tryFixLauncherIconIfNeeded() {
        for (LauncherIcon icon : LauncherIcon.values()) {
            if (isEnabled(icon)) {
                return;
            }
        }

        applyIcon(LauncherIcon.DEFAULT);
    }

    public static boolean isEnabled(LauncherIcon icon) {
        Context ctx = ApplicationLoader.applicationContext;
        int i = ctx.getPackageManager().getComponentEnabledSetting(icon.getComponentName(ctx));
        return i == PackageManager.COMPONENT_ENABLED_STATE_ENABLED || i == PackageManager.COMPONENT_ENABLED_STATE_DEFAULT && icon == LauncherIcon.DEFAULT;
    }

    public static void setIcon(LauncherIcon icon) {
        if (icon.premium && !org.telegram.messenger.UserConfig.hasPremiumOnAccounts()) return;
        ApplicationLoader.applicationContext.getSharedPreferences("toxicgram_icon",0).edit().putBoolean("manual",true).apply();
        applyIcon(icon);
    }

    public static void applyServerDefault(String key) {
        if (ApplicationLoader.applicationContext == null) return;
        if (ApplicationLoader.applicationContext.getSharedPreferences("toxicgram_icon",0).getBoolean("manual",false)) return;
        LauncherIcon icon;
        try { icon=LauncherIcon.valueOf(key); } catch (Exception e) { return; }
        if (icon.premium || isEnabled(icon)) return;
        applyIcon(icon);
    }

    public static void enforcePremium() {
        if (org.telegram.messenger.UserConfig.hasPremiumOnAccounts()) return;
        for (LauncherIcon icon : LauncherIcon.values()) {
            if (icon.premium && isEnabled(icon)) { applyIcon(LauncherIcon.DEFAULT); return; }
        }
    }

    private static void applyIcon(LauncherIcon icon) {
        Context ctx = ApplicationLoader.applicationContext;
        PackageManager pm = ctx.getPackageManager();
        // Enable the replacement first, so the app never loses all launchers.
        pm.setComponentEnabledSetting(icon.getComponentName(ctx), PackageManager.COMPONENT_ENABLED_STATE_ENABLED, PackageManager.DONT_KILL_APP);
        for (LauncherIcon i : LauncherIcon.values()) {
            if (i != icon) pm.setComponentEnabledSetting(i.getComponentName(ctx), PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP);
        }
    }

    public enum LauncherIcon {
        DEFAULT("DefaultIcon", R.drawable.toxicgram_launcher_image, android.R.color.transparent, R.string.AppIconDefault),
        VINTAGE("VintageIcon", R.drawable.toxicgram_icon_vintage, android.R.color.transparent, R.string.AppIconVintage),
        AQUA("AquaIcon", R.drawable.toxicgram_icon_aqua, android.R.color.transparent, R.string.AppIconAqua),
        PREMIUM("PremiumIcon", R.drawable.toxicgram_icon_premium, android.R.color.transparent, R.string.AppIconPremium, true),
        TURBO("TurboIcon", R.drawable.toxicgram_icon_turbo, android.R.color.transparent, R.string.AppIconTurbo, true),
        NOX("NoxIcon", R.drawable.toxicgram_icon_nox, android.R.color.transparent, R.string.AppIconNox, true);

        public final String key;
        public final int background;
        public final int foreground;
        public final int title;
        public final boolean premium;

        private ComponentName componentName;

        public ComponentName getComponentName(Context ctx) {
            if (componentName == null) {
                componentName = new ComponentName(ctx.getPackageName(), "org.telegram.messenger." + key);
            }
            return componentName;
        }

        LauncherIcon(String key, int background, int foreground, int title) {
            this(key, background, foreground, title, false);
        }

        LauncherIcon(String key, int background, int foreground, int title, boolean premium) {
            this.key = key;
            this.background = background;
            this.foreground = foreground;
            this.title = title;
            this.premium = premium;
        }
    }
}
