export function getAssetMeta(symbol = "") {
  if (symbol.endsWith(".NS") || symbol.endsWith(".BO")) {
    return {
      currency: "INR",
      currencySymbol: "₹",
      locale: "en-IN",
      timezone: "Asia/Kolkata",
      tzLabel: "IST",
      isIndia: true,
      isCrypto: false,
    };
  }
  if (symbol.endsWith("USDT")) {
    return {
      currency: "USDT",
      currencySymbol: "$",
      locale: "en-US",
      timezone: "UTC",
      tzLabel: "UTC",
      isIndia: false,
      isCrypto: true,
    };
  }
  return {
    currency: "USD",
    currencySymbol: "$",
    locale: "en-US",
    timezone: "America/New_York",
    tzLabel: "ET",
    isIndia: false,
    isCrypto: false,
  };
}

export function formatNumber(value, symbol = "", maxDecimals = 2) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  const { locale } = getAssetMeta(symbol);
  return Number(value).toLocaleString(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: maxDecimals,
  });
}

export function formatMoney(value, symbol = "", maxDecimals = 2) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  const { currencySymbol } = getAssetMeta(symbol);
  return `${currencySymbol}${formatNumber(value, symbol, maxDecimals)}`;
}

export function formatUSD(value, maxDecimals = 2) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return `$${Number(value).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: maxDecimals,
  })}`;
}

export function formatMarketTime(seconds, symbol = "") {
  if (!seconds) return "—";
  const { timezone, tzLabel, isIndia } = getAssetMeta(symbol);
  const formatted = new Date(seconds * 1000).toLocaleString(isIndia ? "en-IN" : "en-US", {
    timeZone: timezone,
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  return `${formatted} ${tzLabel}`;
}

export function quoteStatusLabel(status) {
  const labels = {
    live: "Live",
    delayed: "Delayed",
    last_close: "Last close",
    historical: "Historical",
    simulated: "Simulated",
  };
  return labels[status] || status || "Unknown";
}
