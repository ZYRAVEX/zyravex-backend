import { api } from "../core/api.js";

let countryOptions;

export async function fillCountries(select, internationalMobile = "") {
  if (!countryOptions) {
    const display = new Intl.DisplayNames(["en"], { type: "region" });
    countryOptions = (await api("/webapp/country-codes")).map(item => ({
      region: item.region, code: "+" + item.code, name: display.of(item.region) || item.region,
    })).sort((a, b) => a.name.localeCompare(b.name));
  }
  const previous = select.value;
  select.replaceChildren(new Option("Select a country", ""),
    ...countryOptions.map(c => new Option(c.name + " (" + c.code + ")", c.region)));
  const match = countryOptions.filter(c => internationalMobile.startsWith(c.code))
    .sort((a, b) => b.code.length - a.code.length)[0];
  select.value = match?.region || previous || "IN";
  return match ? internationalMobile.slice(match.code.length) : internationalMobile;
}

export function prepareMobile(body) {
  const country = countryOptions?.find(option => option.region === body.country);
  if (!country) throw new Error("Select a country and dialing code.");
  const local = body.mobile.trim().replace(/[ ()-]/g, "");
  if (!/^\d+$/.test(local)) throw new Error("Enter the mobile number without the country code.");
  body.mobile = local;
}
