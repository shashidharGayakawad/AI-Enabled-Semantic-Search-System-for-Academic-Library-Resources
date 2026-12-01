import React, { useState } from 'react';
import { createNote } from '../api';

const NoteForm = ({ onNoteCreated, token }) => {
    const [title, setTitle] = useState('');
    const [content, setContent] = useState('');
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);

    const handleSubmit = async (e) => {
        e.preventDefault();
        setLoading(true);
        setError(null);
        try {
            await createNote({ title, content }, token);
            setTitle('');
            setContent('');
            if (onNoteCreated) onNoteCreated();
        } catch (err) {
            setError('Failed to create note. Please try again.');
            console.error(err);
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="note-form-card">
            <h2 style={{ marginBottom: '1.5rem', fontSize: '1.5rem', fontWeight: '600' }}>Create New Note</h2>
            {error && <p style={{ color: '#ef4444', marginBottom: '1rem' }}>{error}</p>}
            <form onSubmit={handleSubmit}>
                <div className="form-group">
                    <label className="form-label" htmlFor="title">
                        Title
                    </label>
                    <input
                        id="title"
                        type="text"
                        value={title}
                        onChange={(e) => setTitle(e.target.value)}
                        className="form-input"
                        placeholder="Enter note title"
                        required
                    />
                </div>
                <div className="form-group">
                    <label className="form-label" htmlFor="content">
                        Content
                    </label>
                    <textarea
                        id="content"
                        value={content}
                        onChange={(e) => setContent(e.target.value)}
                        className="form-textarea"
                        placeholder="Enter note content"
                        rows="4"
                        required
                    />
                </div>
                <button
                    type="submit"
                    disabled={loading}
                    className="btn-primary"
                >
                    {loading ? 'Creating...' : 'Create Note'}
                </button>
            </form>
        </div>
    );
};

export default NoteForm;
