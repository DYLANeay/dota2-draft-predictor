// Explore: click a hero (or press Enter in the search bar) to see its statistics.

$(document).ready(function () {
    const output = $("#outputExplore");

    $(".hero").click(function () {
        $.get(`/stats/${$(this).data("heroid")}`, function (data) {
            output.val(JSON.stringify(data, undefined, 4));
        });
    });
});
