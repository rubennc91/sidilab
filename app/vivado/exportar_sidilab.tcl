# exportar_sidilab.tcl: prepara un proyecto de Vivado para importarlo en SiDiLab URJC.
#
# Uso: con el proyecto abierto en Vivado, Tools > Run Tcl Script... y elige este fichero.
# Deja en la carpeta del proyecto sidilab_exportado.zip (y la carpeta sidilab_exportado) con:
#   - el XSA del block design (sin bitstream: no hace falta sintetizar ni implementar),
#   - el VHDL o Verilog de tus IP y de tus modulos,
#   - los XDC del proyecto.
# Despues, en SiDiLab: Importar de Vivado, y sube el .zip junto con el C de Vitis (los .c y .h de la carpeta src).
#
# Probado con Vivado 2019.2. No cambia nada de tu proyecto salvo generar los productos del block design.

namespace eval sidilab {
    proc aviso {t} { puts "SiDiLab: $t" }

    proc copia {f dst} {
        file mkdir $dst
        file copy -force $f [file join $dst [file tail $f]]
    }

    # Ficheros HDL dentro de la carpeta de una IP empaquetada (sin la interfaz grafica ni los drivers)
    proc hdl_de {dir} {
        set r {}
        foreach f [glob -nocomplain -directory $dir *] {
            if {[file isdirectory $f]} {
                if {[lsearch -exact {xgui drivers bd example_designs utils} [file tail $f]] < 0} {
                    set r [concat $r [hdl_de $f]]
                }
            } elseif {[regexp -nocase {\.(vhd|vhdl|v|sv)$} $f]} {
                lappend r $f
            }
        }
        return $r
    }

    proc exporta {} {
        if {[catch {current_project} proy]} {
            error "SiDiLab: abre antes tu proyecto de Vivado (File > Open Project) y vuelve a ejecutar este script."
        }
        set dir [get_property DIRECTORY [current_project]]
        set out [file join $dir sidilab_exportado]
        set zip [file join $dir sidilab_exportado.zip]
        file delete -force $out $zip
        file mkdir $out
        set info [list "vivado [version -short]" "part [get_property PART [current_project]]" "top [get_property top [current_fileset]]"]
        set bp [get_property BOARD_PART [current_project]]
        if {$bp ne ""} { lappend info "board_part $bp" }

        # 1. Block design: XSA y las IP que no son de Xilinx
        set bds [get_files -quiet -of_objects [get_filesets sources_1] *.bd]
        set wrappers {}
        if {[llength $bds] > 1} { aviso "hay [llength $bds] block designs; se exporta [file tail [lindex $bds 0]]." }
        if {[llength $bds]} {
            set bd [lindex $bds 0]
            set nombre [file rootname [file tail $bd]]
            lappend wrappers "${nombre}_wrapper"
            open_bd_design $bd
            aviso "generando los productos del block design $nombre..."
            generate_target all $bd
            if {[llength [info commands write_hw_platform]]} {
                write_hw_platform -fixed -force -file [file join $out "${nombre}_wrapper.xsa"]
            } else {
                write_hwdef -force -file [file join $out "${nombre}_wrapper.hdf"]
            }
            set hechas {}
            foreach c [get_bd_cells -quiet -hierarchical -filter {TYPE == ip}] {
                set vlnv [get_property VLNV $c]
                # las IP de Xilinx son xilinx.com:ip:...; las empaquetadas por el alumno pueden ser xilinx.com:user:...
                if {[string match "xilinx.com:ip:*" $vlnv] || [string match "xilinx.com:module_ref:*" $vlnv] || [lsearch -exact $hechas $vlnv] >= 0} { continue }
                lappend hechas $vlnv
                set def [lindex [get_ipdefs -quiet -all $vlnv] 0]
                if {$def eq ""} { aviso "no encuentro la IP $vlnv en el catalogo: subela a mano."; continue }
                set ip [lindex [split $vlnv :] 2]
                set fs [hdl_de [file dirname [get_property XML_FILE_NAME $def]]]
                foreach f $fs { copia $f [file join $out ip $ip] }
                aviso "IP $ip: [llength $fs] ficheros."
            }
        }

        # 2. Fuentes del proyecto (modulos RTL y module references), sin los generados del block design
        set n 0
        foreach f [get_files -quiet -of_objects [get_filesets sources_1] -filter {FILE_TYPE =~ "VHDL*" || FILE_TYPE == Verilog || FILE_TYPE == SystemVerilog}] {
            if {[regexp {[/\\](bd|ip)[/\\]} $f] || [lsearch -exact $wrappers [file rootname [file tail $f]]] >= 0} { continue }
            copia $f [file join $out hdl]
            incr n
        }
        if {$n} { aviso "fuentes del proyecto: $n ficheros." }

        if {!$n && ![llength $bds]} {
            error "SiDiLab: el proyecto no tiene block design ni fuentes VHDL o Verilog. Comprueba que has abierto el proyecto correcto y que sus fuentes no salen en rojo (rutas perdidas)."
        }

        # 3. Restricciones
        set n 0
        foreach f [get_files -quiet -of_objects [get_filesets -filter {FILESET_TYPE == Constrs}] -filter {FILE_TYPE == XDC}] {
            copia $f [file join $out xdc]
            incr n
        }
        if {!$n} { aviso "el proyecto no tiene ningun XDC." }

        set h [open [file join $out sidilab.txt] w]
        puts $h [join $info "\n"]
        close $h

        # 4. Comprimir (Vivado no trae zip: PowerShell en Windows, zip en Linux)
        if {$::tcl_platform(platform) eq "windows"} {
            set ps "Compress-Archive -Path '[string map {' ''} [file nativename $out]]\\*' -DestinationPath '[string map {' ''} [file nativename $zip]]' -Force"
            set ok [expr {![catch {exec powershell.exe -NoProfile -NonInteractive -Command $ps}]}]
        } else {
            set ok [expr {![catch {exec sh -c "cd \"$out\" && zip -qr \"$zip\" ."}]}]
        }
        puts ""
        if {$ok && [file exists $zip]} {
            aviso "LISTO. Sube a SiDiLab este fichero (con tu C de Vitis):"
            puts "    [file nativename $zip]"
        } else {
            aviso "LISTO, pero no he podido comprimir. Sube a SiDiLab todos los ficheros de:"
            puts "    [file nativename $out]"
        }
    }
}

sidilab::exporta
