/**
 * API Request Logger Utility
 * Add to App.jsx to see all API requests in the console
 * Helps identify which endpoint is returning 404
 */

export const setupAPILogger = () => {
  // Log all fetch requests
  const originalFetch = window.fetch;
  window.fetch = function(...args) {
    const url = args[0];
    const options = args[1] || {};
    const method = options.method || 'GET';
    
    console.log(`📤 API Request: ${method} ${url}`);
    
    return originalFetch.apply(this, args)
      .then(response => {
        const status = response.status;
        const statusColor = status >= 200 && status < 300 ? '✓' : '✗';
        const statusColorCode = status >= 200 && status < 300 ? 'color: green' : 'color: red';
        
        console.log(
          `%c${statusColor} Response: ${status}`,
          statusColorCode,
          `from ${method} ${url}`
        );
        
        if (status === 404) {
          console.error(`❌ 404 NOT FOUND: ${method} ${url}`);
          console.warn('Check:');
          console.warn('  1. Is backend running? (python backend\\api.py)');
          console.warn('  2. Is endpoint correct?');
          console.warn('  3. Visit http://127.0.0.1:5001/api to see available endpoints');
        }
        
        return response;
      })
      .catch(error => {
        console.error(
          `%c✗ Request Error: ${error.message}`,
          'color: orange',
          `for ${method} ${url}`
        );
        throw error;
      });
  };

  // Log all axios requests
  const axiosInterceptor = (config) => {
    console.log(`📤 Axios Request: ${config.method?.toUpperCase() || 'GET'} ${config.url}`);
    return config;
  };

  const axiosErrorInterceptor = (error) => {
    if (error.response) {
      const { status, statusText, config } = error.response;
      console.error(
        `%c✗ Axios Response: ${status} ${statusText}`,
        'color: red',
        `from ${config.method?.toUpperCase() || 'GET'} ${config.url}`
      );
      
      if (status === 404) {
        console.error(`❌ 404 NOT FOUND: ${config.method?.toUpperCase() || 'GET'} ${config.url}`);
        console.warn('Common causes:');
        console.warn('  • Backend not running');
        console.warn('  • Wrong endpoint path');
        console.warn('  • Resource doesn\'t exist');
        console.warn(`  → Check available endpoints at: http://127.0.0.1:5001/api`);
      }
    }
    return Promise.reject(error);
  };

  // Hook into axios if available
  if (typeof window !== 'undefined' && window.axios) {
    window.axios.interceptors.request.use(axiosInterceptor);
    window.axios.interceptors.response.use(
      response => response,
      axiosErrorInterceptor
    );
  }

  console.log('%c🔍 API Logger Active', 'color: blue; font-weight: bold');
  console.log('All API requests and responses will be logged above');
};

// Usage in App.jsx:
// import { setupAPILogger } from './utils/apiLogger';
// 
// useEffect(() => {
//   if (process.env.NODE_ENV === 'development') {
//     setupAPILogger();
//   }
// }, []);
