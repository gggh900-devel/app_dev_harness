### Table 3 — Requirements checklist before submitting

| Android (Google Play) | iOS (Apple App Store) |
|---|---|
| **Developer account:** Verified Play Console account and completed developer profile. | **Developer account:** Active Apple Developer Program membership and App Store Connect access. |
| **Build:** Upload a signed Android App Bundle (`.aab`). As of November 28, 2026, new apps and updates must target Android 16 (API level 36) or higher. | **Build:** Upload a release build made with Xcode 26 or later and the iOS 26 SDK or later. |
| **App identity:** Unique package name, app name, version, and release details. | **App identity:** Bundle ID, app name, version/build number, and release details. |
| **Store listing:** App description, icon, screenshots, category, contact details, and any other requested listing assets. | **Store listing:** Description, app icon, screenshots, category, support contact, and any other requested product-page details. |
| **Privacy:** Privacy policy and completed Data safety form, accurately covering the app and its third-party SDKs. | **Privacy:** Privacy policy and completed App Privacy details, accurately covering the app and its third-party SDKs. Include any required privacy manifest and approved-reason declarations. |
| **Content and access declarations:** Complete the content-rating questionnaire and applicable declarations for ads, target audience, app access, and sensitive features. | **Content and access details:** Complete the age-rating questionnaire and provide working reviewer access or clear instructions for sign-in-gated features. |
| **Account deletion:** If users can create accounts, provide an in-app deletion path and a web link for deletion requests. | **Account deletion:** If users can create accounts, provide an in-app way to start account deletion. |
| **Testing:** Test core flows on real devices. For personal developer accounts created after November 13, 2023, Google requires a closed test with at least 12 testers opted in continuously for 14 days before applying for production access. | **Testing:** Test core flows on real devices. TestFlight is optional, but useful for catching problems before submitting. |
| **Final readiness:** Remove placeholder content, resolve crashes and broken features, and ensure declarations match the app’s actual behavior. | **Final readiness:** Remove placeholder content, resolve crashes and broken features, and ensure declarations match the app’s actual behavior. |

Requirements can vary by account type, app category, and region; confirm the current console checklist for your app. <citation src="4,5"></citation><citation src="2"></citation>

### Table 4 — What to expect after submission

| Android (Google Play) | iOS (Apple App Store) |
|---|---|
| **Status and checks:** Play Console shows the release’s review/publishing status. Google may run automated checks and policy review; extra review can take longer. | **Status and checks:** App Store Connect shows the submission status. Apple reviews the app against its guidelines, including functionality, metadata, privacy, and content. |
| **Timing:** Review time varies. Google says some reviews can take up to seven days or longer in exceptional cases; allow extra time for a first launch or policy-sensitive app. | **Timing:** Review time varies. Apple reports that most submissions are reviewed within 24–48 hours, but this is not a guarantee; allow extra time for questions or a resubmission. |
| **If approved:** The app may become available after publishing, or you can use a staged rollout or managed publishing where available. Availability can take time to propagate. | **If approved:** Release according to your selected manual, automatic, or scheduled release option. Store availability may take time to propagate. |
| **If rejected or action is required:** Read the issue in Play Console, correct the build or listing, and resubmit. A request for production access may be a separate step for accounts subject to the closed-testing rule. | **If rejected or action is required:** Read the review message in App Store Connect, make the requested changes, and submit again. You can respond to the reviewer if you need clarification. |
| **After release:** Monitor crashes, reviews, policy notices, and rollout performance; pause or halt a staged rollout if a serious issue appears. | **After release:** Monitor crashes, reviews, and analytics; a phased release can help limit exposure while you watch for problems. |

Review durations are estimates, not promises, and a successful technical check does not guarantee approval. <citation src="1"></citation><citation src="5"></citation>
