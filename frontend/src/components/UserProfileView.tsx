import { useState, useEffect } from 'react';
import { useAuth } from '../features/auth/AuthContext';
import { getMyRegistration } from '../api/registrations';
import { getEvents, EventItem } from '../api/events';

export function UserProfileView() {
  const { user } = useAuth();
  const [registrations, setRegistrations] = useState<{ event: EventItem; reg: any }[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!user) return;
    setLoading(true);
    getEvents()
      .then(async (res: { items: EventItem[] }) => {
        const regs = [];
        for (const ev of res.items) {
          try {
            const reg = await MyRegistrationOrNull(ev.id);
            if (reg) {
              regs.push({ event: ev, reg });
            }
          } catch {
            // no registration for this event
          }
        }
        setRegistrations(regs);
      })
      .finally(() => setLoading(false));
  }, [user]);

  const MyRegistrationOrNull = async (eventId: string) => {
    try {
      return await getMyRegistration(eventId);
    } catch {
      return null;
    }
  };

  if (loading) {
    return <div className="p-8 text-center text-gray-600">Načítám váš profil a registrace...</div>;
  }

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-8">
      <div className="bg-white p-6 rounded-lg shadow-sm border border-gray-200">
        <h2 className="text-2xl font-bold text-emerald-900 mb-4">Uživatelský profil (SkautIS)</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
          <div>
            <p><strong>Jméno a příjmení:</strong> {user?.firstName} {user?.lastName}</p>
            <p><strong>E-mail:</strong> {user?.email}</p>
            <p><strong>Telefon:</strong> {user?.phone || 'Neuvedeno'}</p>
          </div>
          <div>
            <p><strong>Jednotka / Středisko:</strong> {user?.unit || 'Neuvedeno'}</p>
            <p><strong>Role:</strong> {user?.roles?.join(', ')}</p>
          </div>
        </div>
      </div>

      <div className="bg-white p-6 rounded-lg shadow-sm border border-gray-200">
        <h3 className="text-xl font-bold text-gray-900 mb-4">Vaše registrace na akce ({registrations.length})</h3>
        {registrations.length === 0 ? (
          <p className="text-gray-500 text-sm">Zatím nejste registrováni na žádnou akci.</p>
        ) : (
          <div className="space-y-6">
            {registrations.map(({ event, reg }) => (
              <div key={reg.id} className="border border-emerald-200 bg-emerald-50/50 p-5 rounded-lg">
                <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-4">
                  <div>
                    <h4 className="text-lg font-bold text-emerald-950">{event.name}</h4>
                    <p className="text-xs text-gray-600">Akce od {new Date(event.startDate).toLocaleDateString('cs-CZ')} do {new Date(event.endDate).toLocaleDateString('cs-CZ')}</p>
                  </div>
                  <div className="mt-2 md:mt-0">
                    <span className="text-xs font-bold uppercase tracking-wider text-emerald-800 bg-emerald-200 px-3 py-1 rounded-full font-mono">
                      Kód: {reg.code}
                    </span>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm bg-white p-4 rounded border border-emerald-100">
                  <div>
                    <p><strong>Účastník:</strong> {reg.data?.basic?.firstName} {reg.data?.basic?.lastName}</p>
                    <p><strong>Věk:</strong> {reg.ageAtEventStart} let ({reg.isMinor ? 'Nezletilý' : 'Dospělý'})</p>
                  </div>
                  <div>
                    <p><strong>Status:</strong> {reg.status}</p>
                    <p><strong>Role:</strong> {reg.roles?.join(', ')}</p>
                  </div>
                  <div>
                    <p><strong>E-mail:</strong> {reg.data?.contact?.email}</p>
                    <p><strong>Telefon:</strong> {reg.data?.contact?.phone || 'Neuvedeno'}</p>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
