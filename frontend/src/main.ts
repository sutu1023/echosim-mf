import { createApp } from 'vue'
import App from './App.vue'
import AuthorizationWindow from './AuthorizationWindow.vue'
import './style.css'

createApp(location.pathname === '/auth/workspace' ? AuthorizationWindow : App).mount('#app')
