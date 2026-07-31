import React, { useEffect } from 'react';
import { MapContainer, TileLayer, Marker, Popup, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import L from 'leaflet';

// Fix missing marker icons in leaflet
delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png',
});

// Create custom icons based on equipment status
const createIcon = (color) => {
  return new L.Icon({
    iconUrl: `https://raw.githubusercontent.com/pointhi/leaflet-color-markers/master/img/marker-icon-2x-${color}.png`,
    shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png',
    iconSize: [25, 41],
    iconAnchor: [12, 41],
    popupAnchor: [1, -34],
    shadowSize: [41, 41]
  });
};

const icons = {
  IN_USE: createIcon('green'),
  AVAILABLE: createIcon('yellow'),
  OVERDUE: createIcon('red'),
  IN_TRANSIT: createIcon('blue'),
  ALLOCATED: createIcon('blue'),
  IN_SERVICE: createIcon('black'),
  DEFAULT: createIcon('grey')
};

// Component to dynamically adjust map bounds based on markers
function MapBounds({ equipmentList }) {
  const map = useMap();
  useEffect(() => {
    if (equipmentList && equipmentList.length > 0) {
      const bounds = L.latLngBounds(
        equipmentList
          .filter(eq => eq.lat && eq.lon)
          .map(eq => [eq.lat, eq.lon])
      );
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [50, 50] });
      }
    }
  }, [equipmentList, map]);
  return null;
}

export function LiveMap({ equipmentList, onInspectAsset }) {
  // Default center if no equipment
  const center = [19.0760, 72.8777]; // Mumbai coordinates as fallback

  return (
    <div className="h-[500px] w-full rounded-none border border-[#222222] relative z-0">
      <MapContainer 
        center={center} 
        zoom={7} 
        style={{ height: '100%', width: '100%', background: '#0a0a0a' }}
        zoomControl={false}
      >
        <TileLayer
          url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
        />
        <MapBounds equipmentList={equipmentList} />
        
        {equipmentList.map((eq) => {
          if (!eq.lat || !eq.lon) return null;
          
          let statusGroup = eq.status;
          if (eq.status.startsWith('IN_TRANSIT')) statusGroup = 'IN_TRANSIT';
          const icon = icons[statusGroup] || icons.DEFAULT;

          return (
            <Marker key={eq.id} position={[eq.lat, eq.lon]} icon={icon}>
              <Popup className="cat-map-popup text-black">
                <div className="p-1">
                  <h4 className="font-bold text-xs">{eq.id}</h4>
                  <p className="text-[10px] text-gray-600 mb-2">{eq.type} - {eq.spec_tonnes}T</p>
                  <p className="text-[10px]"><span className="font-semibold">Status:</span> {eq.status}</p>
                  <p className="text-[10px]"><span className="font-semibold">Site:</span> {eq.site_name || 'Dealer Yard'}</p>
                  {onInspectAsset && (
                    <button 
                      onClick={() => onInspectAsset(eq.id)}
                      className="mt-2 text-[10px] font-bold text-blue-600 hover:underline"
                    >
                      View Details
                    </button>
                  )}
                </div>
              </Popup>
            </Marker>
          );
        })}
      </MapContainer>
    </div>
  );
}
