from flask import Flask, render_template, request, jsonify, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import os

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///content.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')

db = SQLAlchemy(app)

# Categories
CATEGORIES = ['Viral Tweets', 'Marketing Strategies & Resources']

class Content(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    url = db.Column(db.String(500), nullable=False, unique=True)
    content_type = db.Column(db.String(50), nullable=False)  # tweet, article, youtube, audio, video
    category = db.Column(db.String(100), nullable=False)

    # Core content
    title = db.Column(db.String(500))
    text = db.Column(db.Text)  # Main text content or transcript
    author = db.Column(db.String(200))

    # Metrics (for tweets)
    likes = db.Column(db.Integer)
    retweets = db.Column(db.Integer)
    views = db.Column(db.Integer)

    # Metadata
    source_date = db.Column(db.DateTime)
    screenshot_path = db.Column(db.String(500))
    thumbnail_url = db.Column(db.String(500))
    duration = db.Column(db.String(50))  # For video/audio

    # System
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'url': self.url,
            'content_type': self.content_type,
            'category': self.category,
            'title': self.title,
            'text': self.text,
            'author': self.author,
            'likes': self.likes,
            'retweets': self.retweets,
            'views': self.views,
            'source_date': self.source_date.isoformat() if self.source_date else None,
            'screenshot_path': self.screenshot_path,
            'thumbnail_url': self.thumbnail_url,
            'duration': self.duration,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


@app.route('/')
def index():
    recent_items = Content.query.order_by(Content.created_at.desc()).limit(3).all()
    return render_template('index.html', categories=CATEGORIES, recent_items=recent_items)


@app.route('/browse')
def browse():
    category = request.args.get('category', '')
    content_type = request.args.get('type', '')

    query = Content.query

    if category:
        query = query.filter(Content.category == category)
    if content_type:
        query = query.filter(Content.content_type == content_type)

    items = query.order_by(Content.created_at.desc()).all()
    return render_template('browse.html', items=items, categories=CATEGORIES,
                         selected_category=category, selected_type=content_type)


@app.route('/search')
def search():
    q = request.args.get('q', '')
    if not q:
        return render_template('search.html', items=[], query='', categories=CATEGORIES)

    # Full-text search across title, text, and author
    items = Content.query.filter(
        db.or_(
            Content.title.ilike(f'%{q}%'),
            Content.text.ilike(f'%{q}%'),
            Content.author.ilike(f'%{q}%')
        )
    ).order_by(Content.created_at.desc()).all()

    return render_template('search.html', items=items, query=q, categories=CATEGORIES)


@app.route('/add', methods=['GET', 'POST'])
def add():
    if request.method == 'GET':
        return render_template('add.html', categories=CATEGORIES)

    # Handle POST - add new content
    from extractors import extract_content

    url = request.form.get('url', '').strip()
    category = request.form.get('category', '')

    if not url:
        return render_template('add.html', categories=CATEGORIES, error='URL is required')

    if not category:
        return render_template('add.html', categories=CATEGORIES, error='Category is required')

    # Check if URL already exists
    existing = Content.query.filter_by(url=url).first()
    if existing:
        return render_template('add.html', categories=CATEGORIES,
                             error='This URL has already been added')

    # Extract content from URL
    try:
        data = extract_content(url)
    except Exception as e:
        return render_template('add.html', categories=CATEGORIES,
                             error=f'Failed to extract content: {str(e)}')

    # Create new content entry
    content = Content(
        url=url,
        content_type=data.get('content_type', 'article'),
        category=category,
        title=data.get('title'),
        text=data.get('text'),
        author=data.get('author'),
        likes=data.get('likes'),
        retweets=data.get('retweets'),
        views=data.get('views'),
        source_date=data.get('source_date'),
        thumbnail_url=data.get('thumbnail_url'),
        duration=data.get('duration'),
    )

    db.session.add(content)
    db.session.commit()

    return redirect(url_for('browse'))


@app.route('/item/<int:id>')
def view_item(id):
    item = Content.query.get_or_404(id)
    return render_template('item.html', item=item, categories=CATEGORIES)


@app.route('/item/<int:id>/delete', methods=['POST'])
def delete_item(id):
    item = Content.query.get_or_404(id)
    db.session.delete(item)
    db.session.commit()
    return redirect(url_for('browse'))


@app.route('/api/content', methods=['GET'])
def api_list_content():
    items = Content.query.order_by(Content.created_at.desc()).all()
    return jsonify([item.to_dict() for item in items])


@app.route('/api/content/<int:id>', methods=['GET'])
def api_get_content(id):
    item = Content.query.get_or_404(id)
    return jsonify(item.to_dict())


# Initialize database
with app.app_context():
    db.create_all()


if __name__ == '__main__':
    app.run(debug=True, port=5000)
