export interface HubMetadata {
  code: string;
  city: string;
  region: string;
}

export const CITY_HUBS: readonly HubMetadata[] = [
  { code: "HYD", city: "Hyderabad", region: "Telangana" },
  { code: "BLR", city: "Bengaluru", region: "Karnataka" },
  { code: "MAA", city: "Chennai", region: "Tamil Nadu" },
  { code: "BOM", city: "Mumbai", region: "Maharashtra" },
  { code: "DEL", city: "Delhi NCR", region: "Delhi / Noida" },
  { code: "PNQ", city: "Pune", region: "Maharashtra" },
  { code: "CCU", city: "Kolkata", region: "West Bengal" },
];

export function getHubCityName(hubCode: string): string {
  const upper = hubCode.trim().toUpperCase();
  const match = CITY_HUBS.find((hub) => hub.code === upper);
  return match ? match.city : upper;
}
