// Compatibility shim. Real auth uses auth-api.js + panel session cookies.
export {authDemo,isDemoSignedIn,selectedPlan,selectPlan,requestDemoCode,verifyDemoCode,logout,googleAuthAvailable,startGoogleAuth,refreshAuth} from './auth-api.js';
