import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';

/**
 * Ensures route changes start at the top of the page.
 * React Router v6 does not automatically reset scroll position on navigation.
 */
export default function ScrollToTop() {
  const location = useLocation();

  useEffect(() => {
    // If a hash is provided, attempt to scroll to that element first.
    if (location.hash) {
      const id = location.hash.replace('#', '');
      // Slight delay to allow the next page's DOM to render.
      window.requestAnimationFrame(() => {
        const el = document.getElementById(id);
        if (el) {
          el.scrollIntoView({ block: 'start' });
          return;
        }
        // Fallback to top if the anchor target doesn't exist.
        window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
      });
      return;
    }

    window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
  }, [location.pathname, location.search, location.hash]);

  return null;
}
