// Live2D Cubism Core 4
// Ideally this should be local, but using CDN for now
const cubism4Model = "https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js";

function loadScript(url) {
    return new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = url;
        script.onload = resolve;
        script.onerror = reject;
        document.head.appendChild(script);
    });
}

(async function main() {
    // await loadScript(cubism4Model); // Loaded in HTML

    const app = new PIXI.Application({
        view: document.getElementById('canvas'),
        autoStart: true,
        resizeTo: window,
        transparent: true,
        backgroundAlpha: 0
    });
    
    // Explicitly clear background
    app.renderer.backgroundColor = 0x000000;
    app.renderer.backgroundAlpha = 0;

    const { Live2DModel } = PIXI.live2d;

    // Load the model
    // Path relative to this HTML file
    const modelPath = "../live2d/huohuo/huohuo.model3.json";
    
    let model;
    window.__pet_model_loaded = false;
    
    // Define global functions immediately to prevent ReferenceError
    window.setExpression = function(expName) {
        if (model) {
            console.log("Setting expression:", expName);
            try {
                model.expression(expName);
            } catch(e) { console.error("Error setting expression:", e); }
        } else {
            console.warn("Model not loaded yet, ignoring expression:", expName);
        }
    };
    
    window.triggerMotion = function(group) {
        if (model) {
            console.log("Triggering motion:", group);
            try {
                model.motion(group);
            } catch(e) { console.error("Error triggering motion:", e); }
        } else {
            console.warn("Model not loaded yet, ignoring motion:", group);
        }
    };

    let bodyRotationScale = 0;
    window.setBodyRotationScale = function(scale) {
        bodyRotationScale = scale;
        console.log("Body Rotation Scale set to:", bodyRotationScale);
    };

    window.setParam = function(id, value) {
        if (model && model.internalModel && model.internalModel.coreModel) {
             const core = model.internalModel.coreModel;
             // Cubism 4 SDK uses setParameterValueById
             if (core.setParameterValueById) {
                 core.setParameterValueById(id, value);
             } else if (core.addParameterValueById) {
                 // Fallback or alternative
                 core.addParameterValueById(id, value); 
             }
        }
    };

    let aimX = 0, aimY = 0;
    let curX = 0, curY = 0;
    let __lastLog = 0;
    window.updatePointer = function(px, py) {
        const w = window.innerWidth || 1;
        const h = window.innerHeight || 1;
        const nx = ((px - w * 0.5) / (w * 0.5));
        const ny = ((py - h * 0.5) / (h * 0.5));
        aimX = Math.max(-1, Math.min(1, nx));
        aimY = Math.max(-1, Math.min(1, ny));
        const now = Date.now();
        if (now - __lastLog > 500) { console.debug("updatePointer", px, py); __lastLog = now; }
    };
    
    try {
        model = await Live2DModel.from(modelPath);
        app.stage.addChild(model);

        model.visible = true;
        model.alpha = 1;

        // Fit to window
        fitToWindow(model);

        // Some platforms (notably macOS WebEngine) can miss the first paint.
        // Refitting and forcing a render on the next ticks stabilizes first-frame visibility.
        const refit = () => {
            try {
                app.renderer.resize(window.innerWidth || 1, window.innerHeight || 1);
            } catch (e) {
            }
            fitToWindow(model);
            try {
                app.renderer.render(app.stage);
            } catch (e) {
            }
        };
        setTimeout(refit, 0);
        setTimeout(refit, 100);
        setTimeout(refit, 500);
        
        // Handle window resize
        window.addEventListener('resize', () => {
            refit();
        });
        
        // Interaction
        model.on('hit', (hitAreas) => {
            if (hitAreas.includes('Body')) {
                model.motion('TapBody');
            }
        });

        window.__pet_model_loaded = true;
        console.log("Model loaded successfully");
        const canvas = document.getElementById('canvas');
        try {
            canvas.style.touchAction = 'none';
        } catch (e) {
        }

        canvas.addEventListener('click', (ev) => {
            console.log('__PET_EVT__ click');
        });
        canvas.addEventListener('dblclick', (ev) => {
            console.log('__PET_EVT__ dblclick');
        });
        canvas.addEventListener('contextmenu', (ev) => {
            try { ev.preventDefault(); } catch (e) {}
            console.log('__PET_EVT__ contextmenu');
        });

        canvas.addEventListener('mousemove', (ev) => {
            window.updatePointer(ev.clientX, ev.clientY);
        });
        app.ticker.add(() => {
            const s = 0.15;
            curX += (aimX - curX) * s;
            curY += (aimY - curY) * s;
            if (!model || !model.internalModel || !model.internalModel.coreModel) return;
            const core = model.internalModel.coreModel;
            if (core.addParameterValueById) {
                core.addParameterValueById('ParamEyeBallX', curX);
                core.addParameterValueById('ParamEyeBallY', curY);
                core.addParameterValueById('ParamAngleX', curX * 30);
                core.addParameterValueById('ParamAngleY', -curY * 20);
                core.addParameterValueById('ParamBodyAngleX', curX * bodyRotationScale);
                core.addParameterValueById('ParamBodyAngleY', -curY * bodyRotationScale);
            } else {
                core.setParameterValueById('ParamEyeBallX', curX);
                core.setParameterValueById('ParamEyeBallY', curY);
                core.setParameterValueById('ParamAngleX', curX * 30);
                core.setParameterValueById('ParamAngleY', -curY * 20);
                core.setParameterValueById('ParamBodyAngleX', curX * bodyRotationScale);
                core.setParameterValueById('ParamBodyAngleY', -curY * bodyRotationScale);
            }
        }, undefined, PIXI.UPDATE_PRIORITY.LOW);

    } catch (e) {
        window.__pet_model_loaded = false;
        console.error("Failed to load model:", e);
    }

    // Helper to fit model
    function fitToWindow(model) {
        if (!model) return;
        
        console.log(`Debug Window Size: ${window.innerWidth}x${window.innerHeight}`);

        // Reset scale to 1.0 to get accurate original dimensions
        model.scale.set(1.0);
        
        const originalWidth = model.width;
        const originalHeight = model.height;
        
        // Target dimensions (with padding)
        const targetWidth = window.innerWidth;
        const targetHeight = window.innerHeight;
        
        // Calculate scale to fit
        const scaleX = targetWidth / originalWidth;
        const scaleY = targetHeight / originalHeight;
        
        // Use smaller scale to ensure it fits entirely
        let scale = Math.min(scaleX, scaleY);
        
        // Apply a small margin (90% fill)
        scale *= 0.9;

        // Apply scale
        model.scale.set(scale);
        
        // Center the model
        // Note: model.width/height are updated after scaling in some Pixi versions, 
        // but using original * scale is safer here.
        model.x = (window.innerWidth - (originalWidth * scale)) / 2;
        model.y = (window.innerHeight - (originalHeight * scale)) / 2;
        
        console.log(`Resized: Orig ${originalWidth.toFixed(0)}x${originalHeight.toFixed(0)} -> Scale ${scale.toFixed(4)} -> Pos ${model.x.toFixed(0)},${model.y.toFixed(0)}`);
    }

    // --- Web Speech API Support ---
    
    // Store voices to avoid repeated calls
    let _availableVoices = [];
    
    window.updateVoiceList = function() {
        if ('speechSynthesis' in window) {
            _availableVoices = window.speechSynthesis.getVoices();
            // Return JSON string for robust parsing in Python
            const voiceData = _availableVoices.map(v => ({
                name: v.name,
                lang: v.lang,
                uri: v.voiceURI
            }));
            console.log("Voices updated:", voiceData.length);
            return JSON.stringify(voiceData);
        }
        return "[]";
    };

    // Ensure voices are loaded (Chrome/Edge loads them asynchronously)
    if ('speechSynthesis' in window) {
        window.speechSynthesis.onvoiceschanged = window.updateVoiceList;
    }

    window.speakText = function(text, options = {}) {
        console.log("speakText called with:", text, options);
        if (!('speechSynthesis' in window)) {
            console.error("Web Speech API not supported.");
            return;
        }

        // Cancel current speech
        window.speechSynthesis.cancel();
        
        // Ensure not muted/paused?
        if (window.speechSynthesis.paused) {
             window.speechSynthesis.resume();
        }

        const utterance = new SpeechSynthesisUtterance(text);
        
        // Apply options
        if (options.rate) utterance.rate = options.rate; // 0.1 to 10
        if (options.pitch) utterance.pitch = options.pitch; // 0 to 2
        if (options.volume) utterance.volume = options.volume; // 0 to 1
        
        let voice = null;
        
        // Try matching by URI first (More precise)
        if (options.voiceURI) {
             if (_availableVoices.length === 0) _availableVoices = window.speechSynthesis.getVoices();
             voice = _availableVoices.find(v => v.voiceURI === options.voiceURI);
             if (voice) console.log("Matched voice by URI:", voice.name);
        }
        
        // Fallback to name if URI failed or not provided
        if (!voice && options.voiceName) {
            if (_availableVoices.length === 0) _availableVoices = window.speechSynthesis.getVoices();
            voice = _availableVoices.find(v => v.name === options.voiceName);
            if (voice) console.log("Matched voice by Name:", voice.name);
        }

        if (voice) {
            utterance.voice = voice;
        } else if (options.voiceURI || options.voiceName) {
            console.warn(`Voice not found (URI: ${options.voiceURI}, Name: ${options.voiceName}). Using default.`);
        }

        utterance.onstart = () => {
             console.log("Speech started successfully");
        };
        
        utterance.onend = () => {
             console.log("Speech ended");
        };

        utterance.onerror = (e) => {
             console.error("Speech error occurred:", e.error, e);
        };
        
        // Force resume again just in case
        window.speechSynthesis.resume();

        window.speechSynthesis.speak(utterance);
        
        // Monitor speaking state
        setTimeout(() => {
             console.log("Is speaking?", window.speechSynthesis.speaking);
        }, 500);
    };

    window.stopSpeech = function() {
        if ('speechSynthesis' in window) {
            window.speechSynthesis.cancel();
        }
    };

})();
