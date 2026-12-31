// Nanded District Taluka Centers and Known Public Landmarks
export const NANDED_LANDMARKS = [
  { taluka: 'Nanded', lat: 19.1383, lng: 77.3210, name: 'Collectorate Office & Station Road, Nanded City' },
  { taluka: 'Mukhed', lat: 18.1234, lng: 77.6789, name: 'Mukhed Main Market & ST Bus Stand Area' },
  { taluka: 'Degloor', lat: 18.5432, lng: 77.8901, name: 'Degloor Municipal Council & Sub-divisional Hospital' },
  { taluka: 'Biloli', lat: 18.7654, lng: 77.5432, name: 'Biloli Tahsil Office & Kundal Road Junction' },
  { taluka: 'Kandhar', lat: 18.3456, lng: 77.6543, name: 'Kandhar Fort Area & Shivaji Chowk' },
  { taluka: 'Bhokar', lat: 19.2167, lng: 77.6667, name: 'Bhokar ST Bus Depot & Taluka Administrative Center' },
  { taluka: 'Loha', lat: 18.9500, lng: 77.1167, name: 'Loha Market Yard & Highway Chowk' },
  { taluka: 'Hadgaon', lat: 19.4900, lng: 77.6500, name: 'Hadgaon Main Road & Revenue Division' },
  { taluka: 'Kinwat', lat: 19.6300, lng: 78.2000, name: 'Kinwat Tribal Development Block & Forest Office' },
  { taluka: 'Mudkhed', lat: 19.1700, lng: 77.5200, name: 'Mudkhed Railway Junction & Bazar Road' },
  { taluka: 'Ardhapur', lat: 19.2600, lng: 77.4100, name: 'Ardhapur Main Chowk & Tahsil Complex' },
  { taluka: 'Himayatnagar', lat: 19.3400, lng: 77.8900, name: 'Himayatnagar Bus Stop & Market Road' },
  { taluka: 'Dharmabad', lat: 18.9000, lng: 77.8500, name: 'Dharmabad Cotton Market & Railway Station' },
  { taluka: 'Umri', lat: 19.0500, lng: 77.7000, name: 'Umri Town Center & Gram Panchayat' },
  { taluka: 'Naigaon', lat: 18.8500, lng: 77.5300, name: 'Naigaon Sub-District Hospital & Tahsil Office' },
  { taluka: 'Mahur', lat: 19.8300, lng: 77.9100, name: 'Mahur Renuka Devi Mandir & Pilgrim Complex' },
];

/**
 * Resolves a human-readable location name for any ticket
 */
export function resolveLocationName(ticket) {
  if (!ticket) return 'Nanded District, Maharashtra';

  // If ticket has a valid gps_address that isn't just raw coordinates
  if (typeof ticket.gps_address === 'string' && ticket.gps_address.trim() && !ticket.gps_address.trim().startsWith('GPS:')) {
    return ticket.gps_address.trim();
  }

  // Combine broad locality, taluka, and district if available
  const parts = [];
  const locality = typeof ticket.broad_location_locality === 'string' ? ticket.broad_location_locality : (typeof ticket.locality === 'string' ? ticket.locality : '');
  if (locality && locality !== 'Main Ward Area' && locality !== 'District Area' && locality !== 'N/A') {
    parts.push(locality);
  }

  const taluka = typeof ticket.broad_location_taluka === 'string' ? ticket.broad_location_taluka : (typeof ticket.taluka === 'string' ? ticket.taluka : '');
  if (taluka) {
    parts.push(`${taluka} Taluka`);
  }

  const district = typeof ticket.district === 'string' ? ticket.district : 'Nanded';
  parts.push(`${district} District`);

  if (parts.length > 1) {
    return parts.join(', ');
  }

  // If GPS coordinates exist, find the closest landmark in Nanded
  if (ticket.gps_latitude && ticket.gps_longitude) {
    const lat = Number(ticket.gps_latitude);
    const lng = Number(ticket.gps_longitude);
    if (!isNaN(lat) && !isNaN(lng) && lat !== 0 && lng !== 0) {
      let closest = NANDED_LANDMARKS[0];
      let minDist = Infinity;
      for (const item of NANDED_LANDMARKS) {
        const d = Math.hypot(lat - item.lat, lng - item.lng);
        if (d < minDist) {
          minDist = d;
          closest = item;
        }
      }
      return `${closest.name}, Nanded District`;
    }
  }

  if (taluka) {
    return `${taluka} Taluka, Nanded District, Maharashtra`;
  }

  return 'Nanded District, Maharashtra';
}

/**
 * Find closest landmark from live GPS coordinates
 */
export function resolveNearestLandmark(lat, lng, preferredTaluka, preferredDistrict) {
  if (isNaN(lat) || isNaN(lng)) {
    return `${preferredTaluka || 'Nanded'} Taluka, ${preferredDistrict || 'Nanded'} District`;
  }

  let closest = NANDED_LANDMARKS[0];
  let minDist = Infinity;
  for (const item of NANDED_LANDMARKS) {
    const d = Math.hypot(lat - item.lat, lng - item.lng);
    if (d < minDist) {
      minDist = d;
      closest = item;
    }
  }

  return `${closest.name}, Nanded District, Maharashtra`;
}
