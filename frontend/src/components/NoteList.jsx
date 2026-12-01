import React from 'react';

const NoteList = ({ notes, onNoteClick }) => {
  if (notes.length === 0) {
    return <p style={{ textAlign: 'center', color: '#6b7280', marginTop: '2rem' }}>No notes found. Try a different query.</p>;
  }

  return (
    <div className="notes-grid">
      {notes.map((note) => (
        <div key={note.id} className="note-card" onClick={() => onNoteClick(note)}>
          <div className="note-header">
            <h3 className="note-title">{note.title}</h3>
            <span className="similarity-badge">
              {Math.round(note.similarity * 100)}% Match
            </span>
          </div>
          <p className="note-content">{note.content}</p>
          <div className="note-date">
            {new Date(note.created_at).toLocaleDateString()}
          </div>
        </div>
      ))}
    </div>
  );
};

export default NoteList;
