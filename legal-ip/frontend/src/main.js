import { createApp } from 'vue';

import '@fontsource/inter/400.css';
import '@fontsource/inter/500.css';
import '@fontsource/inter/600.css';
import '@fontsource/inter/700.css';
import '@fontsource/noto-sans-sc/400.css';
import '@fontsource/noto-sans-sc/600.css';

import './styles/tokens.css';
import App from './App.vue';
import { colResize, fitSelect, installAutoFitSelects, installOverflowTooltip } from './utils/directives';

installOverflowTooltip();
installAutoFitSelects();
const app = createApp(App);
app.directive('col-resize', colResize);
app.directive('fit-select', fitSelect);
app.mount('#app');
