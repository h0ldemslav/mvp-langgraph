import { useAuth } from '../features/auth/AuthContext';
import { RegistrationDetailView } from '../features/registrations/RegistrationDetailView';

export function UserProfileView() {
  const { user } = useAuth();

  if (!user) {
    return null;
  }

  return (
    <div className="max-w-4xl mx-auto px-4 py-8 space-y-8">
      <div className="bg-white shadow rounded-lg p-6 border border-gray-200">
        <h2 className="text-2xl font-bold text-emerald-900 mb-4">Profil přihlášeného uživatele</h2>
        <div className="space-y-3 text-sm text-gray-700">
          <p><strong>Jméno a příjmení:</strong> {user.firstName} {user.lastName}</p>
          <p><strong>E-mail:</strong> {user.email}</p>
          <p><strong>Skautská jednotka:</strong> {user.unit || 'Neuvedeno'}</p>
          <p><strong>Osoba ID (skautIS):</strong> {user.personId}</p>
          <p><strong>Role v systému:</strong> {user.roles.join(', ')}</p>
        </div>
      </div>

      <div className="space-y-4">
        <h3 className="text-xl font-bold text-emerald-900">Správa registrace na výchozí akci</h3>
        <RegistrationDetailView />
      </div>
    </div>
  );
}
