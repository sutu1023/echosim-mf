import { createApp } from 'vue'
import App from './App.vue'
import AuthorizationWindow from './AuthorizationWindow.vue'
import { startNavigation } from './navigation'
import { pagesBuild } from './pagesRuntime'
import './style.css'

if (pagesBuild) startNavigation()
createApp(!pagesBuild && location.pathname === '/auth/workspace' ? AuthorizationWindow : App).mount('#app')
