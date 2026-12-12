import { useState } from 'react';
import { useAuth } from './AuthContext';
import { getSkautisMockPersons, loginSkautisMock, SkautisPerson } from '../../api/auth';
import { useEffect } from 'react';

export function LoginModal({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
  const { login } = useAuth();
  const [persons, setPersons] = useState<SkautisPerson[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      setLoading(true);
      getSkautisMockPersons()
        .then((res) => {
          setPersons(res.items);
          setLoading(false);
        })
        .catch(() => {
          setError('Nepodařilo se načíst testovací osoby ze skautIS.');
          setLoading(false);
        });
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleSelectPerson = async (personId: string) => {
    try {
      setError(null);
      const res = await loginSkautisMock(personId);
      login(res.token, res.user);
      onClose();
    } catch (err: any) {
      setError('Přihlášení se nezdařilo.');
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50 p-4">
      <div className="bg-white rounded-lg shadow-xl max-w-md w-full p-6 space-y-4">
        <div className="flex justify-between items-center border-b pb-3">
          <h3 className="text-lg font-bold text-emerald-900">Přihlášení přes skautIS (Simulace)</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 font-bold text-xl">&times;</button>
        </div>

        <p className="text-xs text-gray-600">
          Vyberte testovací osobu, se kterou se chcete přihlásit do systému:
        </p>

        {error && (
          <div className="bg-red-50 border-l-4 border-red-500 p-3 text-red-700 text-xs" role="alert">
            {error}
          </div>
        )}

        {loading ? (
          <p className="text-center text-gray-500 py-4 text-sm">Načítám osoby...</p>
        ) : (
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {persons.map((p) => (
              <div
                key={p.personId}
                onClick={() => handleSelectPerson(p.personId)}
                className="border rounded-md p-3 hover:bg-emerald-50 hover:border-emerald-300 cursor-pointer transition flex justify-between items-center"
              >
                <div>
                  <h4 className="font-semibold text-gray-900 text-sm">{p.firstName} {p.lastName}</h4>
                  <p className="text-xs text-gray-500">{p.unit || 'Bez jednotky'} • {p.email}</p>
                </div>
                {p.isAdmin && (
                  <span className="bg-emerald-100 text-emerald-800 text-[10px] px-2 py-0.5 rounded font-bold">Admin</span>
                )}
              </div>
            ))}
          </div>
        )}

        <div className="flex justify-end pt-2 border-t">
          <button
            onClick={onClose}
            className="bg-gray-200 hover:bg-gray-300 text-gray-700 text-xs px-4 py-2 rounded font-medium"
          >
            Zavřít
          </button>
        </div>
      </div>
    </div>
  );
}
