import React, { useState } from 'react';
import NoteForm from './components/NoteForm';
import SearchBar from './components/SearchBar';
import NoteList from './components/NoteList';
import NoteModal from './components/NoteModal';
import Login from './components/Login';
import { searchNotes } from './api';


function App() {
  const [notes, setNotes] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedNote, setSelectedNote] = useState(null);
  const [token, setToken] = useState(localStorage.getItem('token'));

  const handleLogin = (newToken) => {
    setToken(newToken);
    localStorage.setItem('token', newToken);
  };

  const handleLogout = () => {
    setToken(null);
    localStorage.removeItem('token');
  };

  const handleSearch = async (query) => {
    setLoading(true);
    try {
      const results = await searchNotes(query);
      setNotes(results);
    } catch (error) {
      console.error("Search failed", error);
    } finally {
      setLoading(false);
    }
  };

  const handleNoteCreated = () => {
    // Optionally refresh search or clear list
    alert("Note created successfully!");
  };

  return (
    <div className="app-container">
      <header className="app-header">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <h1>Semantic Note Finder</h1>
            <p>Intelligent search for your digital brain</p>
          </div>
          {token && (
            <button onClick={handleLogout} className="auth-header-btn">
              Logout
            </button>
          )}
        </div>
      </header>

      <main className="app-main">
        <section className="input-section">
          {token ? (
            <NoteForm onNoteCreated={handleNoteCreated} token={token} />
          ) : (
            <Login onLogin={handleLogin} />
          )}
        </section>

        <section className="search-section">
          <SearchBar onSearch={handleSearch} />
          {loading ? (
            <div className="loading">Searching...</div>
          ) : (
            <NoteList notes={notes} onNoteClick={setSelectedNote} />
          )}
        </section>
      </main>

      <NoteModal
        note={selectedNote}
        onClose={() => setSelectedNote(null)}
      />
    </div>
  );
}

export default App;
