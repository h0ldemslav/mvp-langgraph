import { useState, useEffect } from 'react';
import { getEvents, EventItem } from '../../api/events';

export function EventList() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getEvents()
      .then((res) => {
        setEvents(res.items);
      })
      .catch(() => {
        setError('Nepodařilo se načíst seznam akcí.');
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  if (loading) {
    return <div className="p-8 text-center text-gray-600">Načítám akce...</div>;
  }

  if (error) {
    return <div className="p-8 text-center text-red-600">{error}</div>;
  }

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      <div className="mb-6 flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Nadcházející skautské akce</h2>
          <p className="text-sm text-gray-600">Vyberte si akci a přihlaste sebe nebo svou družinu.</p>
        </div>
      </div>

      {events.length === 0 ? (
        <div className="bg-white rounded-lg p-8 text-center text-gray-500 shadow-sm border border-gray-200">
          V tuto chvíli nejsou k dispozici žádné akce.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {events.map((ev) => (
            <div key={ev.id} className="bg-white rounded-lg shadow-sm border border-gray-200 overflow-hidden flex flex-col justify-between hover:shadow-md transition">
              <div className="p-6">
                <h3 className="text-xl font-bold text-emerald-900 mb-2">{ev.name}</h3>
                <p className="text-sm text-gray-600 mb-4 line-clamp-3">{ev.description || 'Bez popisu.'}</p>
                <div className="text-xs text-gray-500 space-y-1">
                  <p><strong>Začátek:</strong> {new Date(ev.startDate).toLocaleDateString('cs-CZ')}</p>
                  <p><strong>Konec:</strong> {new Date(ev.endDate).toLocaleDateString('cs-CZ')}</p>
                  <p><strong>Kapacita:</strong> {ev.maxCapacity || 'Neomezeno'}</p>
                </div>
              </div>
              <div className="bg-gray-50 px-6 py-4 border-t border-gray-100 flex justify-between items-center">
                <span className="text-xs font-semibold px-2.5 py-1 bg-emerald-100 text-emerald-800 rounded-full">
                  Registrace otevřena
                </span>
                <button
                  onClick={() => alert(`Detail akce: ${ev.name}`)}
                  className="text-emerald-700 hover:text-emerald-900 font-medium text-sm"
                >
                  Detail akce →
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
