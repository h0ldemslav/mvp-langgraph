export default function App() {
  return (
    <div className="min-h-screen flex flex-col">
      <header className="bg-emerald-800 text-white shadow-sm">
        <div className="max-w-5xl mx-auto px-4 py-4 flex items-center justify-between">
          <h1 className="text-lg font-semibold">Registrační systém akcí – Junák</h1>
          <nav aria-label="Hlavní navigace" className="text-sm">
            <span className="opacity-90">MVP kostra</span>
          </nav>
        </div>
      </header>
      <main className="flex-1 max-w-5xl w-full mx-auto px-4 py-8">
        <section className="bg-white rounded-lg border border-slate-200 p-6 shadow-sm">
          <h2 className="text-xl font-semibold mb-2">Vítejte v registračním systému</h2>
          <p className="text-slate-600">
            Základní kostra aplikace je připravena pro implementaci jednotlivých vertikálních řezů.
          </p>
        </section>
      </main>
    </div>
  );
}
