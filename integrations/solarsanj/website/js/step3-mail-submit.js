(function () {
  "use strict";

  function readJsonStorage(sessionKey, localKey) {
    try {
      const s = sessionStorage.getItem(sessionKey);
      if (s) return JSON.parse(s);
    } catch (_) {}

    try {
      const l = localStorage.getItem(localKey);
      if (l) return JSON.parse(l);
    } catch (_) {}

    return {};
  }

  function readArrayStorage(sessionKey, localKey) {
    const value = readJsonStorage(sessionKey, localKey);
    return Array.isArray(value) ? value : [];
  }

  function step3Toast(message) {
    if (window.UIUtils?.toast) {
      window.UIUtils.toast(message);
      return;
    }
    alert(message);
  }

  function readStep1Data() {
    const candidates = [
      ["solar_calc_step1", "solar_calc_step1"],
      ["step1", "step1"],
      ["calculator_step1", "calculator_step1"],
      ["solar_step1", "solar_step1"]
    ];

    for (const [sessionKey, localKey] of candidates) {
      const data = readJsonStorage(sessionKey, localKey);
      if (data && Object.keys(data).length) {
        return data;
      }
    }

    return {};
  }

  function readStep2Data() {
    return readJsonStorage("solar_calc_step2", "solar_calc_step2");
  }

  function readStep3Items() {
    return readArrayStorage("solar_calc_step3_items", "solar_calc_step3_items_backup");
  }

  function readStep3Summary() {
    return readJsonStorage("solar_calc_step3_summary", "solar_calc_step3_summary_backup");
  }

  function buildStep3Payload() {
    let finalOutput = {};
    try {
      if (typeof window.finalStage3Output === "function") {
        finalOutput = window.finalStage3Output() || {};
      }
    } catch (_) {}

    return {
      step1: readStep1Data(),
      step2: readStep2Data(),
      step3: {
        ...finalOutput,
        items: readStep3Items()
      },
      rawSummary: readStep3Summary(),
      sentAt: new Date().toISOString()
    };
  }

  async function sendStep3MailPayload() {
    const payload = buildStep3Payload();

    const response = await fetch("/api/send_email.php", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload)
    });

    let json = {};
    try {
      json = await response.json();
    } catch (_) {}

    if (!response.ok || !json?.ok) {
      throw new Error(json?.message || "ارسال ایمیل ناموفق بود");
    }

    return json;
  }

  function getStep3ItemsCount() {
    if (Array.isArray(window.items)) {
      return window.items.length;
    }
    return readStep3Items().length;
  }

  document.addEventListener("DOMContentLoaded", function () {
    const form = document.getElementById("step3");
    const btnNext = document.getElementById("btnNext");

    if (!form) return;

    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      event.stopPropagation();
      event.stopImmediatePropagation();

      const itemsCount = getStep3ItemsCount();
      if (itemsCount === 0) {
        step3Toast("حداقل یک ردیف اضافه کنید");
        return;
      }

      if (btnNext) {
        btnNext.disabled = true;
      }

      try {
        if (typeof window.saveAll === "function") {
          window.saveAll();
        }

        if (typeof window.finalStage3Output === "function") {
          window.finalStage3Output();
        }

        await sendStep3MailPayload();

        window.location.href = "calculator4.html";
      } catch (error) {
        console.error(error);
        step3Toast(error?.message || "ارسال ایمیل ناموفق بود");
        if (btnNext) {
          btnNext.disabled = false;
        }
      }
    }, true);
  });
})();