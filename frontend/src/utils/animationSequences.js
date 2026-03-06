/**
 * Animation Sequences for T-Shape Visualizations
 * Defines transformation functions for depth, breadth, and comparison animations
 *
 * Depth  → tall vertical column for top-1 domain; thin horizontal bar for rest
 * Breadth → wide evenly-spaced columns per domain (equal emphasis)
 * Comparison → T / I / Pi / Dash archetype shapes
 * Reset  → interpolate back to radial tree positions
 */

import * as d3 from 'd3';
import { easeInOutCubic } from './easing';

/* ------------------------------------------------------------------ */
/* helpers                                                             */
/* ------------------------------------------------------------------ */

const _skillsOf = (nodes) => nodes.filter(n => n.type === 'skill');
const _domainsOf = (nodes) => nodes.filter(n => n.type === 'domain');

function _domainAverages(skills) {
    const map = {};
    skills.forEach(s => {
        const d = s.domain || 'Other';
        if (!map[d]) map[d] = { domain: d, totalConf: 0, count: 0, nodes: [] };
        map[d].totalConf += (s.confidence || 0);
        map[d].count++;
        map[d].nodes.push(s);
    });
    return Object.values(map)
        .map(d => ({ ...d, avgConf: d.totalConf / d.count }))
        .sort((a, b) => b.avgConf - a.avgConf);
}

function lerp(a, b, t) { return a + (b - a) * t; }

/* ------------------------------------------------------------------ */
/* DEPTH – one tall pillar for top domain, thin bar for the rest       */
/* ------------------------------------------------------------------ */
export const depthAnimation = (nodes, metrics, progress, dimensions) => {
    const skills = _skillsOf(nodes);
    if (skills.length === 0) return nodes;

    const domainAvgs = _domainAverages(skills);
    const primaryDomain = domainAvgs[0]?.domain;

    const W = dimensions.width;
    const H = dimensions.height;
    const cx = W / 2;
    const topY = 60;

    const primarySkills = skills.filter(s => s.domain === primaryDomain)
        .sort((a, b) => (b.confidence || 0) - (a.confidence || 0));
    const allSecondarySkills = skills.filter(s => s.domain !== primaryDomain);

    const t = easeInOutCubic(progress);

    return nodes.map(node => {
        let tx, ty;

        if (node.type === 'root') {
            tx = cx; ty = topY;
        } else if (node.type === 'domain') {
            if (node.domain === primaryDomain) {
                tx = cx; ty = topY + 55;
            } else {
                // Secondary domains stay centered but moved to reflect they're in the bar
                tx = cx;
                ty = topY + H - 100;
            }
        } else if (node.type === 'person') {
            tx = node.x; ty = node.y;
        } else {
            /* skill */
            if (node.domain === primaryDomain) {
                // DEPTH: tall vertical pillar in center
                const idx = primarySkills.findIndex(n => n.id === node.id);
                const spacing = Math.min(60, (H - 200) / Math.max(primarySkills.length, 1));
                tx = cx;
                ty = topY + 120 + idx * spacing;
            } else {
                // DEPTH: ALL other skills in thin horizontal bar at bottom
                const idx = allSecondarySkills.findIndex(n => n.id === node.id);
                const barWidth = Math.min(W * 0.9, allSecondarySkills.length * 80);
                tx = cx - barWidth / 2 + (idx + 0.5) * (barWidth / Math.max(allSecondarySkills.length, 1));
                ty = topY + H - 120;
            }
        }

        return { ...node, x: lerp(node.x, tx, t), y: lerp(node.y, ty, t) };
    });
};

/* ------------------------------------------------------------------ */
/* BREADTH – equal-width columns per domain (wide, equal emphasis)    */
/* ------------------------------------------------------------------ */
export const breadthAnimation = (nodes, metrics, progress, dimensions) => {
    const skills = _skillsOf(nodes);
    if (skills.length === 0) return nodes;
    
    const domainAvgs = _domainAverages(skills);
    if (domainAvgs.length === 0) return nodes;
    
    const domainOrder = domainAvgs.map(d => d.domain);
    const numDomains = domainOrder.length;

    const W = dimensions.width;
    const H = dimensions.height;
    const topY = 60;
    const padding = W * 0.08;
    const availableWidth = W - 2 * padding;
    const colW = availableWidth / numDomains;

    const t = easeInOutCubic(progress);

    return nodes.map(node => {
        let tx, ty;

        if (node.type === 'root') {
            tx = W / 2; ty = topY;
        } else if (node.type === 'domain') {
            // BREADTH: domains spread evenly across full width
            const di = domainOrder.indexOf(node.domain);
            if (di >= 0) {
                tx = padding + colW * (di + 0.5);
                ty = topY + 55;
            } else {
                return node;
            }
        } else if (node.type === 'person') {
            tx = node.x; ty = node.y;
        } else {
            // skill node - BREADTH: stacked vertically in domain columns
            const di = domainOrder.indexOf(node.domain);
            if (di >= 0) {
                const colCenter = padding + colW * (di + 0.5);
                const domSkills = skills.filter(n => n.domain === node.domain);
                const si = domSkills.findIndex(n => n.id === node.id);
                
                // BREADTH: tight vertical stacking in each column, no horizontal spread
                const vertSpacing = Math.min(55, (H - 200) / Math.max(domSkills.length, 1));
                tx = colCenter; // Stay in column center
                ty = topY + 130 + si * vertSpacing;
            } else {
                return node;
            }
        }

        return { ...node, x: lerp(node.x, tx, t), y: lerp(node.y, ty, t) };
    });
};

/* ------------------------------------------------------------------ */
/* COMPARISON – T / I / Pi / Dash archetype shapes                    */
/* ------------------------------------------------------------------ */
export const comparisonAnimation = (nodes, shapeType, progress, dimensions) => {
    const skills = _skillsOf(nodes);
    const domainAvgs = _domainAverages(skills);
    const domainOrder = domainAvgs.map(d => d.domain);
    const sorted = [...skills].sort((a, b) => (b.confidence || 0) - (a.confidence || 0));

    const W = dimensions.width;
    const H = dimensions.height;
    const cx = W / 2;
    const topY = 60;

    const t = easeInOutCubic(progress);

    return nodes.map(node => {
        let tx, ty;

        if (node.type === 'root') {
            tx = cx; ty = topY;
        } else if (node.type === 'domain') {
            const di = domainOrder.indexOf(node.domain);
            tx = cx - (domainOrder.length * 130 / 2) + di * 130 + 65;
            ty = topY + 55;
        } else if (node.type === 'person') {
            tx = node.x; ty = node.y;
        } else {
            switch (shapeType) {
                case 'I': {
                    const idx = sorted.findIndex(n => n.id === node.id);
                    const sp = Math.min(50, (H - 200) / Math.max(sorted.length, 1));
                    tx = cx;
                    ty = topY + 120 + idx * sp;
                    break;
                }
                case 'T': {
                    const primary = domainAvgs[0]?.domain;
                    if (node.domain === primary) {
                        const pn = domainAvgs[0].nodes.sort((a, b) => (b.confidence || 0) - (a.confidence || 0));
                        const idx = pn.findIndex(n => n.id === node.id);
                        const sp = Math.min(55, (H - 250) / Math.max(pn.length, 1));
                        tx = cx;
                        ty = topY + 160 + idx * sp;
                    } else {
                        const sec = skills.filter(n => n.domain !== primary);
                        const idx = sec.findIndex(n => n.id === node.id);
                        const span = Math.min(W * 0.8, sec.length * 90);
                        tx = cx - span / 2 + (idx + 0.5) * (span / Math.max(sec.length, 1));
                        ty = topY + 120;
                    }
                    break;
                }
                case 'Pi': {
                    const d1 = domainAvgs[0]?.domain;
                    const d2 = domainAvgs[1]?.domain || d1;
                    if (node.domain === d1) {
                        const pn = domainAvgs[0].nodes;
                        const idx = pn.findIndex(n => n.id === node.id);
                        tx = cx - 200;
                        ty = topY + 160 + idx * 55;
                    } else if (node.domain === d2) {
                        const pn = domainAvgs[1]?.nodes || [];
                        const idx = pn.findIndex(n => n.id === node.id);
                        tx = cx + 200;
                        ty = topY + 160 + idx * 55;
                    } else {
                        const bar = skills.filter(n => n.domain !== d1 && n.domain !== d2);
                        const idx = bar.findIndex(n => n.id === node.id);
                        const span = Math.min(W * 0.6, bar.length * 80);
                        tx = cx - span / 2 + (idx + 0.5) * (span / Math.max(bar.length, 1));
                        ty = topY + 120;
                    }
                    break;
                }
                default: {
                    const idx = sorted.findIndex(n => n.id === node.id);
                    const span = Math.min(W * 0.85, sorted.length * 100);
                    tx = cx - span / 2 + (idx + 0.5) * (span / Math.max(sorted.length, 1));
                    ty = topY + 160;
                }
            }
        }

        return { ...node, x: lerp(node.x, tx, t), y: lerp(node.y, ty, t) };
    });
};

/* ------------------------------------------------------------------ */
/* RESET – interpolate back to radial tree (original) positions        */
/* ------------------------------------------------------------------ */
export const resetAnimation = (nodes, originalNodes, progress) => {
    const t = easeInOutCubic(progress);
    return nodes.map(node => {
        const original = originalNodes.find(n => n.id === node.id);
        if (!original) return node;
        return {
            ...node,
            x: lerp(node.x, original.x, t),
            y: lerp(node.y, original.y, t)
        };
    });
};

/* ------------------------------------------------------------------ */
/* Factory                                                             */
/* ------------------------------------------------------------------ */
export const getAnimationSequence = (type) => {
    const sequences = {
        depth: depthAnimation,
        breadth: breadthAnimation,
        comparison: comparisonAnimation,
        reset: resetAnimation
    };
    return sequences[type] || resetAnimation;
};
