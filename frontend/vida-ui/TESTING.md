# VIDA AI — UI verification

## Passed in browser (desktop environment)
- Public Sites origin opens the interface without a ChatGPT sign-in gate.
- Direct static route entries for Pricing, Login, Signup, Verify Email, Recover Access and Checkout resolve and display the appropriate UI.
- Initial Login displays email only; no OTP fields.
- Invalid email displays an error without entering the verification stage.
- Valid demo email replaces details with six OTP inputs; email input is absent. The scene is retained during the content swap.
- OTP clipboard paste distributes all six digits, and focus advances to the last field.
- Wrong OTP displays the expected error. Correct demo code completes verification.
- Explicit demo expiration displays an expired-code state; resend prepares a fresh simulated code and a new countdown.
- Annual plan selection survives login and OTP, and the correct annual Checkout is displayed.
- Signup requires name, valid email and country. Successful details display the OTP stage. Change Email restores name, email and country values.
- Google sign-in opens a clearly labeled informational demo dialog, without OAuth or credential collection.
- Recover Access displays email then the same shared OTP component; it has no password field.
- Continue to Payment displays an informational demo dialog; no real payment begins.
- Persian Pricing displays Persian digits, correct rial amounts and 17.4% annual savings.
- Theme and language switches work. Dashboard preview opens in Persian and preserves direction.
- The existing original logo, approved industrial wordmark and engineering illustration remain.

## Code and arithmetic checks
- Syntax checks for all JavaScript modules.
- Three centralized plan values: 999, 9900, 29900 cents.
- At the fixed sample rate of 2,712,000 IRR/USD, computed amounts are 27,092,880 / 268,488,000 / 810,888,000 IRR.
- Annual savings: 2,088 cents and 17.4%, calculated from central values.
- Static index entries exist for all documented routes and load root-relative JS/CSS.
- Obsolete $79 offer removed from application markup.

## Verification limits
- WebGL is unavailable in this cloud browser. Static fallback was observed; live WebGL rendering, pointer response and GPU performance were not visually verified here.
- CSS includes responsive breakpoints and reduced-motion behavior. The complete 1440 / 1280 / 1024 / 768 / 390 / 360 px viewport matrix and physical mobile keyboard behavior were not manually exercised.
- Refresh reconstructs transient form details from defaults. Selected plan and demo-session marker survive in sessionStorage; personal form details and OTP digits do not persist across a full reload.
- The custom domain remains pending DNS verification and SSL. No DNS records were modified by this work.
- No real backend, authentication, email, subscriptions or payments were tested or connected.

## Authentication priority completion pass
- Header now has separate Login and Sign Up links on desktop and mobile.
- Login, Sign Up, Verify Email and Recover Access have the requested titles and subtitles.
- Auth form appears in the first desktop column; the shared energy scene opens in its globe/network view.
- A direct Verify Email visit without a pending email now shows a return-to-login empty state and no OTP inputs.
- OTP transitions keep the outer card and scene mounted. Change Email uses the same in-place content transition.
- Signup-to-OTP-to-Dashboard completed successfully without a selected plan.
- Login-to-OTP-to-Dashboard completed successfully without a selected plan.
- Recover Access-to-OTP-to-Checkout completed successfully with the previously selected Lifetime plan.
- Incorrect code, expiry, resend and correct code tested in the shared OTP component.
- Automatic focus advance and Backspace-to-previous-field observed in browser.
- Email fields and six OTP boxes were checked to be mutually exclusive (0 email inputs, 6 OTP boxes in stage two).
- Login at a 360px iframe viewport and Signup at 390px were visually inspected. Document content width equaled viewport width in both cases (no horizontal overflow). These are desktop-browser iframe layout checks, not physical-device tests.
- RTL and Light/Dark controls remain available; native mobile keyboard behavior remains untested.
