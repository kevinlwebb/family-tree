/**
 * Interactive Family Tree Graph powered by Cytoscape.js + Dagre.
 * Loads graph data from /api/tree and member details from /api/members/:id.
 */
(function () {
  "use strict";

  const container = document.getElementById("cy");
  if (!container) return;

  const searchInput = document.getElementById("tree-search");
  const btnLineage = document.getElementById("btn-lineage");
  const btnLayout = document.getElementById("btn-layout");
  const btnZoomIn = document.getElementById("btn-zoom-in");
  const btnZoomOut = document.getElementById("btn-zoom-out");
  const btnFit = document.getElementById("btn-fit");
  const btnExport = document.getElementById("btn-export");
  const drawer = document.getElementById("member-drawer");
  const drawerBody = document.getElementById("drawer-body");
  const drawerClose = document.getElementById("drawer-close");

  let cy = null;
  let rankDir = "TB";
  let selectedNodeId = null;
  let lineageActive = false;

  function buildLayoutOptions(direction) {
    return {
      name: "dagre",
      rankDir: direction,
      nodeSep: 75,
      rankSep: 110,
      edgeSep: 28,
      padding: 40,
      animate: true,
      animationDuration: 300,
    };
  }

  function runLayout(direction) {
    if (!cy) return;
    // Only use parent -> child edges for hierarchical ranking so partners stay on the same row.
    const hierarchical = cy.elements('node, edge[relationship_type = "parent"]');
    return hierarchical.layout(buildLayoutOptions(direction)).run();
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text || "";
    return div.innerHTML;
  }

  function clearLineage() {
    lineageActive = false;
    btnLineage.classList.remove("active");
    if (cy) {
      cy.elements().removeClass("faded highlighted");
    }
  }

  function highlightLineage(node) {
    if (!cy || !node) return;
    cy.elements().addClass("faded").removeClass("highlighted");

    const visited = new Set([node.id()]);
    const collect = (startNode, direction) => {
      const queue = [startNode];
      while (queue.length > 0) {
        const current = queue.shift();
        const edges =
          direction === "ancestors"
            ? current.incomers('edge[relationship_type = "parent"]')
            : current.outgoers('edge[relationship_type = "parent"]');

        edges.forEach((edge) => {
          edge.removeClass("faded").addClass("highlighted");
          const nextNode = direction === "ancestors" ? edge.source() : edge.target();
          if (!visited.has(nextNode.id())) {
            visited.add(nextNode.id());
            nextNode.removeClass("faded").addClass("highlighted");
            queue.push(nextNode);
          }
        });
      }
    };

    node.removeClass("faded").addClass("highlighted");
    collect(node, "ancestors");
    collect(node, "descendants");

    // Also keep direct partners of the selected member visible.
    node.connectedEdges('edge[relationship_type = "partner"]').forEach((edge) => {
      edge.removeClass("faded").addClass("highlighted");
      edge.connectedNodes().removeClass("faded").addClass("highlighted");
    });

    lineageActive = true;
    btnLineage.classList.add("active");
  }

  function renderChips(title, items) {
    if (!items || items.length === 0) return "";
    const chips = items
      .map(
        (m) =>
          `<button type="button" class="chip" data-focus-member="${m.id}">${escapeHtml(
            m.full_name
          )}</button>`
      )
      .join("");
    return `<div class="drawer-section"><h5>${title}</h5><div class="chip-list">${chips}</div></div>`;
  }

  async function openDrawer(memberId) {
    drawer.classList.remove("hidden");
    drawerBody.innerHTML = `<p class="muted small">Loading details...</p>`;

    try {
      const res = await fetch(`/api/members/${memberId}`);
      if (!res.ok) throw new Error("Failed to load member");
      const m = await res.json();

      const avatarHtml = m.portrait_url
        ? `<img src="${escapeHtml(m.portrait_url)}" alt="${escapeHtml(m.full_name)}">`
        : `<span>${escapeHtml(m.initials)}</span>`;

      drawerBody.innerHTML = `
        <div class="drawer-profile">
          <div class="avatar avatar-md">${avatarHtml}</div>
          <div>
            <h4>${escapeHtml(m.display_name)}</h4>
            ${m.lifespan ? `<div class="muted small">${escapeHtml(m.lifespan)}</div>` : ""}
            ${m.birth_place ? `<div class="muted small">${escapeHtml(m.birth_place)}</div>` : ""}
          </div>
        </div>
        ${m.bio ? `<p class="small">${escapeHtml(m.bio)}</p>` : ""}
        ${renderChips("Parents", m.parents)}
        ${renderChips("Partners", m.partners)}
        ${renderChips("Children", m.children)}
        ${renderChips("Siblings", m.siblings)}
        <div class="drawer-actions">
          <a href="/members/${m.id}" class="btn btn-primary btn-sm">Full Profile</a>
          <a href="/members/${m.id}/edit" class="btn btn-secondary btn-sm">Edit</a>
          <a href="/members/new?parent_id=${m.id}" class="btn btn-ghost btn-sm">+ Child</a>
          <a href="/members/new?partner_id=${m.id}" class="btn btn-ghost btn-sm">+ Partner</a>
        </div>
      `;

      drawerBody.querySelectorAll("[data-focus-member]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const targetId = btn.getAttribute("data-focus-member");
          focusMemberById(Number(targetId));
        });
      });
    } catch (_err) {
      drawerBody.innerHTML = `<p class="muted small">Could not load member details.</p>`;
    }
  }

  function focusMemberById(memberId) {
    if (!cy) return;
    const node = cy.getElementById(`m${memberId}`);
    if (!node || node.empty()) return;

    cy.nodes().unselect();
    node.select();
    selectedNodeId = node.id();
    btnLineage.disabled = false;

    if (lineageActive) {
      highlightLineage(node);
    }

    cy.animate({
      center: { eles: node },
      zoom: Math.max(cy.zoom(), 1.05),
      duration: 280,
    });
    openDrawer(memberId);
  }

  async function initTree() {
    const res = await fetch("/api/tree");
    const payload = await res.json();

    cy = cytoscape({
      container,
      elements: payload.elements,
      wheelSensitivity: 0.2,
      minZoom: 0.25,
      maxZoom: 2.5,
      style: [
        {
          selector: "node",
          style: {
            shape: "ellipse",
            width: 66,
            height: 66,
            "background-color": "#e6f0eb",
            "background-image": "data(portrait_url)",
            "background-fit": "cover",
            "border-width": 3,
            "border-color": "#2d6a4f",
            label: (ele) => {
              const name = ele.data("label");
              const span = ele.data("lifespan");
              return span ? `${name}\n${span}` : name;
            },
            "text-valign": "bottom",
            "text-halign": "center",
            "text-margin-y": 8,
            "text-wrap": "wrap",
            "text-max-width": "130px",
            "font-size": 12,
            "font-weight": 600,
            color: "#1c2420",
            "text-background-color": "#ffffff",
            "text-background-opacity": 0.85,
            "text-background-padding": "4px",
            "text-background-shape": "roundrectangle",
          },
        },
        {
          selector: "node:selected",
          style: {
            "border-width": 4,
            "border-color": "#1b4332",
            "overlay-color": "#2d6a4f",
            "overlay-opacity": 0.14,
            "overlay-padding": 6,
          },
        },
        {
          selector: 'edge[relationship_type = "parent"]',
          style: {
            width: 2.2,
            "line-color": "#2d6a4f",
            "target-arrow-color": "#2d6a4f",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
          },
        },
        {
          selector: 'edge[relationship_type = "partner"]',
          style: {
            width: 2.2,
            "line-color": "#d97706",
            "line-style": "dashed",
            "curve-style": "bezier",
          },
        },
        {
          selector: ".faded",
          style: {
            opacity: 0.18,
          },
        },
        {
          selector: ".highlighted",
          style: {
            opacity: 1,
          },
        },
      ],
      layout: { name: "preset" },
    });

    runLayout(rankDir);

    cy.on("tap", "node", (evt) => {
      const node = evt.target;
      selectedNodeId = node.id();
      btnLineage.disabled = false;
      if (lineageActive) {
        highlightLineage(node);
      }
      openDrawer(node.data("member_id"));
    });

    cy.on("tap", (evt) => {
      if (evt.target === cy) {
        selectedNodeId = null;
        btnLineage.disabled = true;
        clearLineage();
        drawer.classList.add("hidden");
      }
    });

    // Support deep links like /#member-3
    const hashMatch = window.location.hash.match(/^#member-(\d+)$/);
    if (hashMatch) {
      cy.one("layoutstop", () => focusMemberById(Number(hashMatch[1])));
    }
  }

  drawerClose.addEventListener("click", () => {
    drawer.classList.add("hidden");
  });

  btnFit.addEventListener("click", () => {
    if (cy) cy.fit(undefined, 40);
  });

  btnZoomIn.addEventListener("click", () => {
    if (cy) cy.zoom({ level: cy.zoom() * 1.2, renderedPosition: { x: container.clientWidth / 2, y: container.clientHeight / 2 } });
  });

  btnZoomOut.addEventListener("click", () => {
    if (cy) cy.zoom({ level: cy.zoom() / 1.2, renderedPosition: { x: container.clientWidth / 2, y: container.clientHeight / 2 } });
  });

  btnLayout.addEventListener("click", () => {
    if (!cy) return;
    rankDir = rankDir === "TB" ? "LR" : "TB";
    btnLayout.textContent = rankDir === "TB" ? "Layout: Top-Down" : "Layout: Left-Right";
    runLayout(rankDir);
  });

  btnLineage.addEventListener("click", () => {
    if (!cy || !selectedNodeId) return;
    if (lineageActive) {
      clearLineage();
    } else {
      highlightLineage(cy.getElementById(selectedNodeId));
    }
  });

  btnExport.addEventListener("click", () => {
    if (!cy) return;
    const pngDataUrl = cy.png({ bg: "#f6f7f5", full: true, scale: 2 });
    const link = document.createElement("a");
    link.href = pngDataUrl;
    link.download = "family-tree.png";
    link.click();
  });

  searchInput.addEventListener("input", () => {
    if (!cy) return;
    const term = searchInput.value.trim().toLowerCase();
    if (!term) {
      clearLineage();
      return;
    }

    const matches = cy.nodes().filter((n) => {
      const label = (n.data("label") || "").toLowerCase();
      const maiden = (n.data("maiden_name") || "").toLowerCase();
      return label.includes(term) || maiden.includes(term);
    });

    cy.elements().addClass("faded").removeClass("highlighted");
    matches.removeClass("faded").addClass("highlighted");
    if (matches.length === 1) {
      cy.animate({ center: { eles: matches[0] }, duration: 220 });
    }
  });

  initTree();
})();
