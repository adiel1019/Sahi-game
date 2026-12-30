# מרוץ החסד – Android & iOS source projects

The live installable web app is https://sahi-race.onrender.com/. These native projects wrap the same HTTPS game and use the same leaderboard. Each app has its own device-token storage; a nickname already registered elsewhere may need recovery or a different nickname.

## Generate projects

From the repository root, with Python 3 and Pillow installed:

    python -m pip install Pillow
    python native/build_mobile.py

## Android
Open `native/generated/android` in Android Studio; use JDK 17, Gradle 8.10.2, Android SDK 35. To create a debug APK: `gradle -p native/generated/android assembleDebug`. The debug build is for testing only. Google Play requires a release app bundle, signing, a developer account and compliance with current submission requirements.

## iOS
On macOS with Xcode and XcodeGen, run `cd native/generated/ios && xcodegen generate`. Open `SahiRace.xcodeproj`, select your signing team and build on an iPhone or simulator. An IPA for distribution needs Apple signing. App Store publication is subject to review, including minimum functionality guidelines.

These wrappers require an internet connection; no backend credentials or API keys are included. Generated sources have not been compiled on a device in this project environment.
